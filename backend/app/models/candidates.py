from pydantic import BaseModel, Field, field_validator, validator
from typing import List, Optional
from datetime import datetime
from bson import ObjectId


class ResumeReviewFinding(BaseModel):
    issue: str
    evidence: str
    blocks_evaluation: bool = False


class ResumeTimelineEntry(BaseModel):
    kind: str
    start_year: Optional[int] = None
    end_year: Optional[int] = None
    institution: str = ""
    company: str = ""
    city: str = ""
    full_time: bool = False
    evidence: str = ""


# Helper function to convert ObjectId to str for serialization
def objectid_to_str(id_val):
    if isinstance(id_val, ObjectId):
        return str(id_val)
    return str(id_val) if id_val else ""


# ============================================================
# Candidate Database Document Model
# ============================================================


class Candidate(BaseModel):
    """Database document model for candidates."""
    id: Optional[str] = Field(default=None, alias="_id")
    name: str = Field(..., description="Candidate full name")
    email: str = Field(..., description="Candidate email (lowercased)")
    resume_text: Optional[str] = Field(
        default=None, description="Full resume text (DO NOT store sensitive details)"
    )
    education: List[str] = Field(
        default_factory=list, description="Education history list"
    )
    experience: List[str] = Field(
        default_factory=list, description="Experience entries list"
    )
    skills: List[str] = Field(
        default_factory=list, description="Skills list"
    )
    project_highlights: List[str] = Field(
        default_factory=list, description="Project highlights list"
    )
    resume_review: List[ResumeReviewFinding] = Field(
        default_factory=list, description="Evidence-backed resume review warnings"
    )
    resume_timeline: List[ResumeTimelineEntry] = Field(
        default_factory=list, description="Structured, source-quoted education and employment dates"
    )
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

    @validator("email")
    def email_must_be_lowercase(cls, v):
        return v.strip().lower()

    @validator("name")
    def name_must_not_be_blank(cls, v):
        if not v.strip():
            raise ValueError("Name must not be blank")
        return v


# ============================================================
# Input Models
# ============================================================


class CandidateCreate(BaseModel):
    """Input model for creating a candidate."""
    name: str = Field(..., min_length=1, description="Candidate full name")
    email: str = Field(..., description="Candidate email (will be lowercased)")
    resume_text: Optional[str] = Field(
        default=None, description="Full resume text (DO NOT store sensitive details)"
    )
    education: List[str] = Field(
        default_factory=list, description="Education history list"
    )
    experience: List[str] = Field(
        default_factory=list, description="Experience entries list"
    )
    skills: List[str] = Field(
        default_factory=list, description="Skills list"
    )
    project_highlights: List[str] = Field(
        default_factory=list, description="Project highlights list"
    )

    model_config = {
        "arbitrary_types_allowed": True,
    }

    @validator("email")
    def email_must_be_lowercase(cls, v):
        return v.strip().lower()

    @validator("name")
    def name_must_not_be_blank(cls, v):
        if not v.strip():
            raise ValueError("Name must not be blank")
        return v


class CandidateUpdate(BaseModel):
    """Input model for updating a candidate."""
    name: Optional[str] = Field(default=None, description="Candidate full name")
    resume_text: Optional[str] = Field(
        default=None, description="Full resume text (DO NOT store sensitive details)"
    )
    education: Optional[List[str]] = Field(
        default=None, description="Education history list"
    )
    experience: Optional[List[str]] = Field(
        default=None, description="Experience entries list"
    )
    skills: Optional[List[str]] = Field(
        default=None, description="Skills list"
    )
    project_highlights: Optional[List[str]] = Field(
        default=None, description="Project highlights list"
    )

    model_config = {
        "arbitrary_types_allowed": True,
    }

    @validator("name")
    def name_must_not_be_blank_if_provided(cls, v):
        if v is not None and not v.strip():
            raise ValueError("Name must not be blank if provided")
        return v


class CandidateResponse(BaseModel):
    """Output model for candidate API responses."""
    id: str = Field(default_factory=lambda: str(ObjectId()), alias="_id")
    name: str
    email: str
    resume_text: Optional[str] = None
    education: List[str]
    experience: List[str]
    skills: List[str]
    project_highlights: List[str]
    resume_review: List[ResumeReviewFinding] = Field(default_factory=list)
    resume_timeline: List[ResumeTimelineEntry] = Field(default_factory=list)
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
