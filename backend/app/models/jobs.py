from pydantic import BaseModel, Field, field_validator, validator
from typing import List, Optional
from datetime import datetime
from bson import ObjectId


# Helper function to convert ObjectId to str for serialization
def objectid_to_str(id_val):
    if isinstance(id_val, ObjectId):
        return str(id_val)
    return str(id_val) if id_val else ""


# ============================================================
# Job Database Document Model
# ============================================================


class Job(BaseModel):
    """Database document model for jobs."""
    id: Optional[str] = Field(default=None, alias="_id")
    title: str = Field(..., description="Job title")
    jd_text: str = Field(..., description="Job description text")
    must_have_skills: List[str] = Field(
        default_factory=list, description="Required/ must-have skills"
    )
    nice_to_have_skills: List[str] = Field(
        default_factory=list, description="Nice-to-have skills"
    )
    required_experience_minimum_years: int = Field(
        default=0, ge=0, le=50, description="Minimum years of experience"
    )
    required_experience_description: str = Field(
        default="", description="Description of experience requirements"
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

    @validator("title")
    def title_must_not_be_blank(cls, v):
        if not v.strip():
            raise ValueError("Title must not be blank")
        return v


# ============================================================
# Input Models
# ============================================================


class JobCreate(BaseModel):
    """Input model for creating a job."""
    title: str = Field(..., description="Job title")
    jd_text: str = Field(..., description="Job description text")
    must_have_skills: List[str] = Field(
        default_factory=list, description="Required/ must-have skills"
    )
    nice_to_have_skills: List[str] = Field(
        default_factory=list, description="Nice-to-have skills"
    )
    required_experience_minimum_years: int = Field(
        default=0, ge=0, le=50, description="Minimum years of experience"
    )
    required_experience_description: str = Field(
        default="", description="Description of experience requirements"
    )

    @validator("title")
    def title_must_not_be_blank(cls, v):
        if not v.strip():
            raise ValueError("Title must not be blank")
        return v


class JobUpdate(BaseModel):
    """Input model for updating a job."""
    title: Optional[str] = Field(default=None, description="Job title")
    jd_text: Optional[str] = Field(default=None, description="Job description text")
    must_have_skills: Optional[List[str]] = Field(
        default=None, description="Required/ must-have skills"
    )
    nice_to_have_skills: Optional[List[str]] = Field(
        default=None, description="Nice-to-have skills"
    )
    required_experience_minimum_years: Optional[int] = Field(
        default=None, ge=0, le=50, description="Minimum years of experience"
    )
    required_experience_description: Optional[str] = Field(
        default=None, description="Description of experience requirements"
    )

    @validator("title")
    def title_must_not_be_blank_if_provided(cls, v):
        if v is not None and not v.strip():
            raise ValueError("Title must not be blank if provided")
        return v


# ============================================================
# Output Model
# ============================================================


class JobResponse(BaseModel):
    """Output model for job API responses."""
    id: str = Field(default_factory=lambda: str(ObjectId()), alias="_id")
    title: str
    jd_text: str
    must_have_skills: List[str]
    nice_to_have_skills: List[str]
    required_experience_minimum_years: int
    required_experience_description: str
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
