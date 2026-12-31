"""
Deterministic in-code skill matcher, experience scorer, and evaluation builder.

Scoring weights (fixed in-code, never LLM-generated):
- Must-have skills:   70 points max
- Nice-to-have skills: 15 points max
- Experience match:   15 points max
Total: 0-100
"""

from datetime import datetime
import re
from typing import Dict, List, Tuple

from app.models.candidates import Candidate
from app.models.jobs import Job


def _build_candidate_corpus(candidate: Candidate) -> str:
    """Build searchable lowercase text from non-protected candidate fields."""
    parts: List[str] = []
    if candidate.skills:
        parts.extend(str(s) for s in candidate.skills)
    if candidate.experience:
        parts.extend(str(e) for e in candidate.experience)
    if candidate.project_highlights:
        parts.extend(str(p) for p in candidate.project_highlights)
    if candidate.education:
        parts.extend(str(ed) for ed in candidate.education)
    if candidate.resume_text:
        parts.append(str(candidate.resume_text))
    return "\n".join(parts)


def _find_skill_evidence(skill: str, corpus: str) -> Tuple[str, str]:
    """
    Match a single skill against candidate corpus.
    Returns (status, quote) where status is 'matched' | 'partial' | 'not_found'.
    """
    cleaned = skill.strip()
    if not cleaned:
        return "not_found", ""

    corpus_lower = corpus.lower()
    skill_lower = cleaned.lower()

    # Exact phrase/word-boundary match
    escaped = re.escape(skill_lower)
    match = re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", corpus_lower)
    if match:
        start = max(0, match.start() - 30)
        end = min(len(corpus), match.end() + 30)
        snippet = " ".join(corpus[start:end].split())
        return "matched", snippet

    # Partial token match for multi-word skills (e.g. "React Native" / "REST APIs")
    tokens = [t for t in re.split(r"[^a-z0-9]+", skill_lower) if len(t) >= 2]
    if len(tokens) > 1:
        matched_tokens = [
            t for t in tokens
            if re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", corpus_lower)
        ]
        if matched_tokens:
            first_match = re.search(
                rf"(?<![a-z0-9]){re.escape(matched_tokens[0])}(?![a-z0-9])",
                corpus_lower,
            )
            snippet = ""
            if first_match:
                start = max(0, first_match.start() - 30)
                end = min(len(corpus), first_match.end() + 30)
                snippet = " ".join(corpus[start:end].split())
            return "partial", snippet

    return "not_found", ""


def _estimate_experience_years(candidate: Candidate) -> Tuple[float, bool, List[str], str]:
    """
    Estimate total experience years from resume text / experience entries.
    Returns (years, dates_confirmed, flags, summary).
    """
    experience_text = "\n".join(str(e) for e in (candidate.experience or []))
    text = "\n".join([experience_text, str(candidate.resume_text or "")])
    flags: List[str] = []

    # 1. Explicit "X+ years of experience" mentions
    explicit_matches = re.findall(
        r"\b(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)(?:\s+of)?\s+(?:experience|exp)\b",
        text,
        flags=re.IGNORECASE,
    )
    explicit_years = max((float(m) for m in explicit_matches), default=0.0)

    # 2. Year ranges like "2019 - 2023" or "2021 - Present"
    current_year = datetime.utcnow().year
    ranges = re.findall(
        r"\b(19\d{2}|20\d{2})\s*[-–—to]+\s*(19\d{2}|20\d{2}|present|current|now)\b",
        experience_text,
        flags=re.IGNORECASE,
    )

    intervals: List[Tuple[int, int]] = []
    for start_str, end_str in ranges:
        start_yr = int(start_str)
        if end_str.lower() in {"present", "current", "now"}:
            end_yr = current_year
        else:
            end_yr = int(end_str)
        if 1970 <= start_yr <= current_year and start_yr <= end_yr <= current_year + 1:
            intervals.append((start_yr, end_yr))

    merged_years = 0.0
    if intervals:
        intervals.sort()
        merged = [intervals[0]]
        for start, end in intervals[1:]:
            prev_start, prev_end = merged[-1]
            if start < prev_end:
                if "overlapping_dates" not in flags:
                    flags.append("overlapping_dates")
                merged[-1] = (prev_start, max(prev_end, end))
            else:
                merged.append((start, end))
        merged_years = sum(max(0, end - start) for start, end in merged)

    estimated = max(explicit_years, merged_years)
    dates_confirmed = bool(explicit_years > 0 or intervals)

    if not dates_confirmed:
        flags.append("missing_dates")
        return 0.0, False, flags, "Experience dates could not be confirmed from resume."

    summary = f"Estimated ~{estimated:.1f} years of experience based on resume text"
    if intervals:
        summary += f" ({len(intervals)} date range{'s' if len(intervals) != 1 else ''} detected)."
    else:
        summary += "."
    return estimated, True, flags, summary


def evaluate_candidate(job: Job, candidate: Candidate) -> Dict:
    """
    Evaluate a candidate against a job using the fixed 70 / 15 / 15 formula.
    """
    corpus = _build_candidate_corpus(candidate)
    must_have_skills = [s.strip() for s in (job.must_have_skills or []) if s.strip()]
    nice_to_have_skills = [s.strip() for s in (job.nice_to_have_skills or []) if s.strip()]
    min_years = int(job.required_experience_minimum_years or 0)

    # Must-have skills (max 70)
    must_have_evidence: List[str] = []
    partial_skills: List[str] = []
    not_found_skills: List[str] = []
    must_earned = 0.0

    if must_have_skills:
        for skill in must_have_skills:
            status, quote = _find_skill_evidence(skill, corpus)
            if status == "matched":
                must_earned += 1.0
                must_have_evidence.append(f"{skill}: \"{quote}\"")
            elif status == "partial":
                must_earned += 0.5
                partial_skills.append(skill)
                must_have_evidence.append(f"{skill} (partial): \"{quote}\"")
            else:
                not_found_skills.append(skill)
        must_have_score = round((must_earned / len(must_have_skills)) * 70)
    else:
        must_have_score = 0

    # Nice-to-have skills (max 15)
    nice_to_have_evidence: List[str] = []
    nice_earned = 0.0

    if nice_to_have_skills:
        for skill in nice_to_have_skills:
            status, quote = _find_skill_evidence(skill, corpus)
            if status == "matched":
                nice_earned += 1.0
                nice_to_have_evidence.append(f"{skill}: \"{quote}\"")
            elif status == "partial":
                nice_earned += 0.5
                if skill not in partial_skills:
                    partial_skills.append(skill)
                nice_to_have_evidence.append(f"{skill} (partial): \"{quote}\"")
        nice_to_have_score = round((nice_earned / len(nice_to_have_skills)) * 15)
    else:
        nice_to_have_score = 0

    # Experience match (max 15)
    estimated_years, dates_confirmed, date_flags, exp_summary = _estimate_experience_years(candidate)
    provisional = False

    if min_years <= 0:
        experience_score = 15 if estimated_years >= 0 else 0
        experience_evidence = (
            f"No minimum experience specified. {exp_summary}"
            if dates_confirmed
            else "No minimum experience specified; dates not confirmed."
        )
    elif not dates_confirmed:
        experience_score = 0
        provisional = True
        experience_evidence = (
            f"Required {min_years}+ years; {exp_summary} Marked provisional for human review."
        )
    else:
        ratio = min(1.0, estimated_years / min_years)
        experience_score = round(ratio * 15)
        experience_evidence = f"Required {min_years}+ years. {exp_summary}"

    # Rescale if job had missing skill categories so valid evaluations still scale out of 100
    available_weight = 15 + (70 if must_have_skills else 0) + (15 if nice_to_have_skills else 0)
    raw_total = must_have_score + nice_to_have_score + experience_score
    rescaled = False

    if 0 < available_weight < 100:
        total = min(100, round((raw_total / available_weight) * 100))
        rescaled = True
    else:
        total = min(100, raw_total)

    status = "provisional" if provisional else "completed"

    return {
        "match_score": int(total),
        "status": status,
        "score_breakdown": {
            "must_have_score": int(must_have_score),
            "nice_to_have_score": int(nice_to_have_score),
            "experience_score": int(experience_score),
            "total": int(total),
            "rescaled": rescaled,
        },
        "partial_skills": partial_skills,
        "not_found_skills": not_found_skills,
        "date_flags": date_flags,
        "provisional": provisional,
        "must_have_evidence": must_have_evidence,
        "nice_to_have_evidence": nice_to_have_evidence,
        "experience_evidence": experience_evidence,
    }
