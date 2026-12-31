from datetime import datetime
from typing import Dict, List

from bson import ObjectId
from bson.errors import InvalidId


def rank_evaluations(evaluations: List[Dict]) -> List[Dict]:
    """Sort evaluations by score and assign competition ranks."""
    ranked = sorted(
        evaluations,
        key=lambda evaluation: (
            -int(evaluation.get("match_score", 0)),
            evaluation.get("evaluated_at") or datetime.min,
        ),
    )

    rank = 0
    previous_score = None
    for index, evaluation in enumerate(ranked):
        score = int(evaluation.get("match_score", 0))
        if score != previous_score:
            rank = index + 1
            previous_score = score
        evaluation["rank"] = rank

    return ranked


def build_ranking_results(
    ranked_evaluations: List[Dict],
    candidates_by_id: Dict[str, Dict],
) -> List[Dict]:
    """Build API ranking rows with candidate identity and score rationale."""
    results = []

    for index, evaluation in enumerate(ranked_evaluations):
        candidate_id = str(evaluation.get("candidate_id", ""))
        candidate = candidates_by_id.get(candidate_id, {})
        must_have_evidence = evaluation.get("must_have_evidence") or []
        nice_to_have_evidence = evaluation.get("nice_to_have_evidence") or []
        not_found_skills = evaluation.get("not_found_skills") or []
        score = int(evaluation.get("match_score", 0))

        explanation = (
            f"Must-have skills contributed "
            f"{evaluation.get('must_have_score', 0)}/70 points "
            f"({len(must_have_evidence)} evidence items; "
            f"{len(not_found_skills)} required skills not found). "
            f"Nice-to-have skills contributed "
            f"{evaluation.get('nice_to_have_score', 0)}/15 points "
            f"({len(nice_to_have_evidence)} evidence items). "
            f"Experience contributed {evaluation.get('experience_score', 0)}/15 points. "
            f"{evaluation.get('experience_evidence') or 'No experience evidence available.'}"
        )
        if evaluation.get("status") == "failed":
            explanation = (
                "Evaluation failed; this is not a valid match assessment. "
                f"{evaluation.get('failure_reason') or ''}"
            ).strip()

        comparison = None
        if index > 0:
            above = ranked_evaluations[index - 1]
            above_score = int(above.get("match_score", 0))
            if score == above_score:
                comparison = (
                    f"Tied with rank #{above['rank']} at {score}% match."
                )
            else:
                comparison = (
                    f"Scored {score}% versus rank #{above['rank']} "
                    f"at {above_score}% ({above_score - score} points lower)."
                )

        results.append({
            "rank": evaluation["rank"],
            "candidate_id": candidate_id,
            "candidate_name": candidate.get("name", ""),
            "candidate_email": candidate.get("email", ""),
            "match_score": score,
            "status": evaluation.get("status", "completed"),
            "failure_reason": evaluation.get("failure_reason"),
            "score_breakdown": {
                "must_have_score": evaluation.get("must_have_score", 0),
                "nice_to_have_score": evaluation.get("nice_to_have_score", 0),
                "experience_score": evaluation.get("experience_score", 0),
                "total": score,
                "rescaled": evaluation.get("rescaled", False),
            },
            "partial_skills": evaluation.get("partial_skills") or [],
            "not_found_skills": not_found_skills,
            "date_flags": evaluation.get("date_flags") or [],
            "provisional": evaluation.get("provisional", False),
            "must_have_evidence": must_have_evidence,
            "nice_to_have_evidence": nice_to_have_evidence,
            "experience_evidence": evaluation.get("experience_evidence", ""),
            "explanation": explanation,
            "comparison_with_above": comparison,
        })

    return results


def filter_evaluations_for_existing_candidates(
    evaluations: List[Dict],
    candidates_by_id: Dict[str, Dict],
) -> List[Dict]:
    """Exclude evaluation records whose candidate has been deleted."""
    return [
        evaluation
        for evaluation in evaluations
        if str(evaluation.get("candidate_id", "")) in candidates_by_id
    ]


def filter_evaluations_for_eligible_candidates(
    evaluations: List[Dict],
    candidates_by_id: Dict[str, Dict],
) -> List[Dict]:
    """Exclude candidates whose deterministic resume review blocks evaluation."""
    return [
        evaluation
        for evaluation in evaluations
        if not any(
            finding.get("blocks_evaluation", False)
            for finding in candidates_by_id.get(
                str(evaluation.get("candidate_id", "")), {}
            ).get("resume_review", [])
        )
    ]


def candidate_object_ids_from_rankings(ranked_evaluations: List[Dict]) -> List[ObjectId]:
    """Extract unique valid ObjectId strings and keep malformed IDs out of lookups."""
    object_ids = []
    seen = set()
    for evaluation in ranked_evaluations:
        candidate_id = str(evaluation.get("candidate_id", ""))
        try:
            object_id = ObjectId(candidate_id)
        except (InvalidId, TypeError):
            continue
        if object_id in seen:
            continue
        seen.add(object_id)
        object_ids.append(object_id)

    return object_ids
