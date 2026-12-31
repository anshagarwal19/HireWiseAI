from pydantic import BaseModel, Field, field_validator, validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from bson import ObjectId


# Helper function to convert ObjectId to str for serialization
def objectid_to_str(id_val):
    if isinstance(id_val, ObjectId):
        return str(id_val)
    return str(id_val) if id_val else ""


# ============================================================
# Evaluation Document Model
# ============================================================


class Evaluation(BaseModel):
    """Database document model for job-candidate evaluations."""
    id: Optional[str] = Field(default=None, alias="_id")
    job_id: str = Field(..., description="Job ID (as string ObjectId)")
    candidate_id: str = Field(..., description="Candidate ID (as string ObjectId)")
    match_score: int = Field(
        default=0, ge=0, le=100, description="Total match score 0-100"
    )
    rank: Optional[int] = Field(
        default=None, ge=1, description="Rank among candidates (1 = best)"
    )
    status: str = Field(
        default="completed",
        description="Evaluation status: completed, provisional, stale, or failed",
    )
    failure_reason: Optional[str] = None
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)
    # Score breakdown
    must_have_score: int = Field(
        default=0, ge=0, le=70, description="Points from must-have skills (max 70)"
    )
    nice_to_have_score: int = Field(
        default=0, ge=0, le=15, description="Points from nice-to-have skills (max 15)"
    )
    experience_score: int = Field(
        default=0, ge=0, le=15, description="Points from required experience (max 15)"
    )
    # Partial skills and gaps
    partial_skills: List[str] = Field(
        default_factory=list,
        description="Skills that were partial match (not full, but found)",
    )
    not_found_skills: List[str] = Field(
        default_factory=list,
        description="Must-have skills not found in resume",
    )
    # Flags
    date_flags: List[str] = Field(
        default_factory=list,
        description="Flags for missing/overlapping/unclear experience dates",
    )
    provisional: bool = Field(
        default=False,
        description="True if experience cannot be confirmed, needs human review",
    )
    # Evidence summaries
    must_have_evidence: List[str] = Field(
        default_factory=list,
        description="Quotes from resume for each matched must-have skill",
    )
    nice_to_have_evidence: List[str] = Field(
        default_factory=list,
        description="Quotes from resume for each matched nice-to-have skill",
    )
    experience_evidence: str = Field(
        default="",
        description="Summary of experience match with dates",
    )

    model_config = {
        "populate_by_name": True,
        "arbitrary_types_allowed": True,
    }

    @validator("status")
    def status_must_be_valid(cls, v):
        allowed = ["completed", "provisional", "stale", "failed"]
        if v not in allowed:
            raise ValueError(f"status must be one of: {allowed}")
        return v


# ============================================================
# Skill Match Result
# ============================================================


class SkillMatch(BaseModel):
    """Result of matching a single skill."""
    skill: str
    status: str = Field(
        description="matched, partial, or not_found"
    )
    quote: str = Field(
        default="",
        description="Exact quote from resume if matched or partial",
    )
    verified: bool = Field(
        default=False,
        description="True if quote was confirmed in resume_text",
    )


# ============================================================
# Score Breakdown
# ============================================================


class ScoreBreakdown(BaseModel):
    """Detailed score breakdown for a candidate."""
    must_have_skills: int = Field(
        ge=0, le=70, description="Points from must-have skills (max 70)"
    )
    nice_to_have_skills: int = Field(
        ge=0, le=15, description="Points from nice-to-have skills (max 15)"
    )
    experience: int = Field(
        ge=0, le=15, description="Points from required experience (max 15)"
    )
    total: int = Field(
        ge=0, le=100, description="Total match score"
    )
    rescaled: bool = Field(
        default=False,
        description="True if job had no items in some category",
    )


# ============================================================
# Flags
# ============================================================


class EvaluationFlags(BaseModel):
    """Flags generated during evaluation."""
    missing_dates: bool = Field(
        default=False, description="Experience dates could not be confirmed"
    )
    overlapping_dates: bool = Field(
        default=False, description="Date ranges overlap illogically"
    )
    conflicting_info: bool = Field(
        default=False, description="Resume and JD have conflicting info"
    )
    employment_gap: bool = Field(
        default=False,
        description="Gap in employment, but NOT penalized per guidelines",
    )
    provisional_review: bool = Field(
        default=False,
        description="Recommend human review due to unclear info",
    )


# ============================================================
# Ranking Explanation
# ============================================================


class RankingExplanation(BaseModel):
    """Explanation for a candidate's rank."""
    rank: int
    match_score: int
    breakdown: ScoreBreakdown
    matched_must_have: List[str]
    partial_skills: List[str]
    not_found_must_have: List[str]
    date_flags: List[str]
    provisional: bool
    evidence_summary: str
    comparison_with_above: Optional[str] = Field(
        default=None,
        description="Why this candidate ranked above the next one",
    )


# ============================================================
# Evaluation Input Schemas
# ============================================================


class EvaluationCreate(BaseModel):
    """Input for creating an evaluation."""
    job_id: str = Field(..., description="Job ID (as string ObjectId)")
    candidate_id: str = Field(..., description="Candidate ID (as string ObjectId)")
    match_score: int = Field(
        ge=0, le=100, description="Match score 0-100"
    )
    rank: Optional[int] = Field(default=None, ge=1, description="Rank")
    status: str = Field(default="completed", description="Evaluation status")
    match_breakdown: Dict[str, Any] = Field(
        default_factory=dict,
        description="Detailed score breakdown and skill matches",
    )
    flags: EvaluationFlags = Field(default_factory=EvaluationFlags)
    provisional: bool = Field(default=False, description="Needs human review")
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)


class ReEvaluationInput(BaseModel):
    """Input for re-running evaluation for a job."""
    job_id: str
    candidate_ids: List[str]
    reset_all: bool = Field(
        default=False,
        description="If True, reset all evaluations for this job",
    )


# ============================================================
# Output Model
# ============================================================


class EvaluationResponse(BaseModel):
    """Output model for evaluation API responses."""
    id: str = Field(default_factory=lambda: str(ObjectId()), alias="_id")
    job_id: str
    candidate_id: str
    match_score: int
    rank: Optional[int] = None
    status: str = "completed"
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)
    must_have_score: int = Field(default=0, ge=0, le=70)
    nice_to_have_score: int = Field(default=0, ge=0, le=15)
    experience_score: int = Field(default=0, ge=0, le=15)
    partial_skills: List[str] = Field(default_factory=list)
    not_found_skills: List[str] = Field(default_factory=list)
    date_flags: List[str] = Field(default_factory=list)
    provisional: bool = False
    must_have_evidence: List[str] = Field(default_factory=list)
    nice_to_have_evidence: List[str] = Field(default_factory=list)
    experience_evidence: str = Field(default="")

    model_config = {
        "populate_by_name": True,
        "arbitrary_types_allowed": True,
    }

    @field_validator("id", mode="before")
    @classmethod
    def stringify_object_id(cls, value):
        return objectid_to_str(value)
