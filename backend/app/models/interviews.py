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
# Interview Database Document Model
# ============================================================


class Interview(BaseModel):
    """Database document model for interview questions."""
    id: Optional[str] = Field(default=None, alias="_id")
    job_id: str = Field(..., description="Job ID (as string ObjectId)")
    candidate_id: str = Field(..., description="Candidate ID (as string ObjectId)")
    questions: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of interview questions with type, skill_tested, rationale, evidence, what_good_covers",
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {
        "populate_by_name": True,
        "arbitrary_types_allowed": True,
    }

    @validator("job_id")
    def job_id_must_be_valid_objectid(cls, v):
        from bson import ObjectId
        try:
            ObjectId(v)
        except Exception:
            raise ValueError("job_id must be a valid ObjectId string")
        return v

    @validator("candidate_id")
    def candidate_id_must_be_valid_objectid(cls, v):
        from bson import ObjectId
        try:
            ObjectId(v)
        except Exception:
            raise ValueError("candidate_id must be a valid ObjectId string")
        return v


# ============================================================
# Onboarding Database Document Model
# ============================================================


class Onboarding(BaseModel):
    """Database document model for onboarding checklists."""
    id: Optional[str] = Field(default=None, alias="_id")
    job_id: str = Field(..., description="Job ID (as string ObjectId)")
    candidate_id: str = Field(..., description="Candidate ID (as string ObjectId)")
    hired_decision: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Hiring decision: job_id, candidate_id, status, decided_at",
    )
    checklist: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="30-day onboarding checklist items",
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {
        "populate_by_name": True,
        "arbitrary_types_allowed": True,
    }

    @validator("job_id")
    def job_id_must_be_valid_objectid(cls, v):
        from bson import ObjectId
        try:
            ObjectId(v)
        except Exception:
            raise ValueError("job_id must be a valid ObjectId string")
        return v

    @validator("candidate_id")
    def candidate_id_must_be_valid_objectid(cls, v):
        from bson import ObjectId
        try:
            ObjectId(v)
        except Exception:
            raise ValueError("candidate_id must be a valid ObjectId string")
        return v


# ============================================================
# Interview Question Schema
# ============================================================


class InterviewQuestion(BaseModel):
    """Single interview question schema."""
    question: str = Field(..., description="The interview question text")
    type: str = Field(
        description="Technical or behavioral",
        pattern="^(technical|behavioral)$",
    )
    skill_tested: str = Field(..., description="Skill this question tests")
    rationale: str = Field(..., description="Why we're asking this question")
    resume_evidence: str = Field(
        default="",
        description="Verified quote from resume, or empty for gap questions",
    )
    what_good_covers: str = Field(
        default="",
        description="What a good answer should cover",
    )


# ============================================================
# Onboarding Task Schema
# ============================================================


class OnboardingTask(BaseModel):
    """Single onboarding task schema."""
    title: str = Field(..., description="Task title")
    description: str = Field(..., description="Task description")
    due_day: int = Field(
        ge=1, le=30, description="Day 1-30 this task is due"
    )
    category: str = Field(
        description="Category of task (e.g., setup, training, documentation)"
    )
    related_skill: str = Field(
        default="",
        description="Skill this task relates to from the JD gaps",
    )
    completed: bool = Field(
        default=False, description="Whether the task is completed"
    )


# ============================================================
# Decision Record Schema
# ============================================================


class HiringDecision(BaseModel):
    """Hiring decision record."""
    job_id: str = Field(..., description="Job ID")
    candidate_id: str = Field(..., description="Candidate ID")
    status: str = Field(
        description="Hired, not_hired, or pending",
        pattern="^(hired|not_hired|pending)$",
    )
    decided_at: datetime = Field(default_factory=datetime.utcnow)


# ============================================================
# Output Models
# ============================================================


class InterviewResponse(BaseModel):
    """Output model for interview API responses."""
    id: str = Field(default_factory=lambda: str(ObjectId()), alias="_id")
    job_id: str
    candidate_id: str
    questions: List[InterviewQuestion] = Field(default_factory=list)
    proposed_interview_date: Optional[str] = None
    email_sent: bool = False
    email_error: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {
        "populate_by_name": True,
        "arbitrary_types_allowed": True,
    }

    @field_validator("id", mode="before")
    @classmethod
    def stringify_object_id(cls, value):
        return objectid_to_str(value)


class OnboardingResponse(BaseModel):
    """Output model for onboarding API responses."""
    id: str = Field(default_factory=lambda: str(ObjectId()), alias="_id")
    job_id: str
    candidate_id: str
    hired_decision: Optional[Dict[str, Any]] = None
    checklist: List[OnboardingTask] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {
        "populate_by_name": True,
        "arbitrary_types_allowed": True,
    }

    @field_validator("id", mode="before")
    @classmethod
    def stringify_object_id(cls, value):
        return objectid_to_str(value)


class OnboardingTaskResponse(BaseModel):
    """Output model for individual onboarding task."""
    id: str = Field(default_factory=lambda: str(ObjectId()), alias="_id")
    title: str
    description: str
    due_day: int
    category: str
    related_skill: str
    completed: bool = False

    model_config = {
        "populate_by_name": True,
        "arbitrary_types_allowed": True,
    }

    @field_validator("id", mode="before")
    @classmethod
    def stringify_object_id(cls, value):
        return objectid_to_str(value)


# ============================================================
# Input Schemas
# ============================================================


class DecisionInput(BaseModel):
    """Input for hiring decision."""
    status: str = Field(
        description="Hired, not_hired, or pending",
        pattern="^(hired|not_hired|pending)$",
    )


class InterviewCreate(BaseModel):
    """Input for creating interview questions."""
    job_id: str = Field(..., description="Job ID")
    candidate_id: str = Field(..., description="Candidate ID")
    force: bool = Field(
        default=False,
        description="If True, regenerates even if interview exists",
    )


class OnboardingCreate(BaseModel):
    """Input for creating onboarding checklist."""
    job_id: str = Field(..., description="Job ID")
    candidate_id: str = Field(..., description="Candidate ID")
    force: bool = Field(
        default=False,
        description="If True, creates even if onboarding exists",
    )

