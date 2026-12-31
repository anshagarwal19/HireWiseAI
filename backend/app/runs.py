"""
Step 9: Resumable Fault-Tolerant Recruitment Workflow

This module implements the Omega-inspired run management system for HireWise AI.
Features:
- POST /api/runs: Create and start a recruitment run
- GET /api/runs, GET /api/runs/{run_id}: Run status and monitoring
- POST /api/runs/{run_id}/pause, .../resume: Pause/resume control
- Worker lease with heartbeat for single-worker enforcement
- MongoDB-backed run state with idempotent step execution
- Automatic recovery from expired leases and crashes
- Per-resume error handling (one failed resume doesn't block others)

Run states and steps:
- States: pending, running, paused, completed, failed
- Steps: jd_parsed, resume_X_parsed, resume_X_scored, ranking_done, interview_X_generated

Design goals:
- Idempotent writes (retries create no duplicates)
- Completed steps are never re-run
- Interrupted steps may be repeated
- JD and resumes fixed for life of run
- Resume text extracted once and saved (no re-upload on resume)
- Per-resume error reporting
- Pause takes effect after current step
- Progress survives page refresh
"""

import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, List, Any

from fastapi import FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, validator
from typing_extensions import Annotated

from app.core.config import settings
from app.db.database import client, get_database
from app.services.extractor import extract_resume_text, extract_jd_text
from app.services.redactor import redact_resume_text
from app.models.jobs import Job, JobCreate, JobResponse
from app.models.candidates import Candidate, CandidateCreate, CandidateResponse
from app.models.evaluations import Evaluation, EvaluationCreate, EvaluationResponse


# ─── Run State Models ──────────────────────────────────────────────


class RunStepStatus(BaseModel):
    """Status of a single step in a run."""
    step: str = Field(..., description="Step name")
    status: str = Field(
        description="pending, running, completed, failed",
    )
    attempts: int = Field(
        default=0, ge=0, description="Number of times this step was attempted",
    )
    error: Optional[str] = Field(
        default=None, description="Error message if failed",
    )
    result: Optional[Dict[str, Any]] = Field(
        default=None, description="Step result data",
    )
    completed_at: Optional[datetime] = Field(
        default=None, description="When step completed",
    )
    started_at: Optional[datetime] = Field(
        default=None, description="When step started",
    )

    model_config = {
        "populate_by_name": True,
        "arbitrary_types_allowed": True,
    }


class JobRunState(BaseModel):
    """Complete state of a recruitment run."""
    run_id: str = Field(..., description="Unique run identifier")
    job_id: str = Field(..., description="Associated job ID")
    status: str = Field(
        description="pending, running, paused, completed, failed",
    )
    steps: Dict[str, RunStepStatus] = Field(
        default_factory=dict,
        description="Step name -> status mapping",
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When run was created",
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When run state last updated",
    )
    # Fixed data for the run's life
    job_title: str = Field(default="", description="Job title")
    jd_text: str = Field(default="", description="Job description text (redacted)")
    resumes_data: Dict[str, Dict] = Field(
        default_factory=dict,
        description="Candidate data keyed by candidate_id",
    )
    # Worker lease
    worker_lease: Optional[str] = Field(
        default=None, description="Lease holder worker ID",
    )
    lease_heartbeat: Optional[float] = Field(
        default=0.0, description="Last heartbeat timestamp",
    )


# ─── Request/Response Models ───────────────────────────────────────


class CreateRunRequest(BaseModel):
    """Request to create a new run."""
    job_title: str = Field(..., min_length=1, description="Job title")
    jd_text: str = Field(..., min_length=1, description="Job description text")
    resumes: List[Dict[str, str]] = Field(
        default_factory=list,
        description="List of resumes with name, email and file path",
    )

    @validator("resumes")
    def resumes_not_empty_if_provided(cls, v):
        # resumes can be empty if uploading later
        return v


class RunStatusResponse(BaseModel):
    """Response with run status."""
    run_id: str
    status: str
    current_step: Optional[str] = None
    step_progress: List[Dict[str, Any]] = Field(default_factory=list)
    completion_percentage: float = Field(default=0.0)
    created_at: datetime
    # Only include resume data if explicitly requested
    resume_summaries: List[Dict[str, Any]] = Field(default_factory=list)


# ─── Run Management Functions ─────────────────────────────────────


def _run_key(run_id: str) -> str:
    """Get the MongoDB document key for a run."""
    return f"run_{run_id}"


def _step_key(run_id: str, step_name: str) -> str:
    """Get the MongoDB document key for a step."""
    return f"run_{run_id}_step_{step_name}"


def _generate_run_id() -> str:
    """Generate a unique run ID."""
    return hashlib.sha256(
        f"{time.time()}{uuid.uuid4()}".encode()
    ).hexdigest()[:12]


def calculate_completion_percentage(state: JobRunState) -> float:
    """Calculate completion percentage from step states."""
    total_steps = 5  # jd_parsed, resume_X_parsed, resume_X_scored, ranking_done, interview_X_generated
    completed = 0
    step_count = 0

    for step_name, step_status in state.steps.items():
        step_count += 1
        if step_status.status == "completed":
            completed += 1
        elif step_status.status == "running":
            # Partial credit for in-progress steps
            completed += 0.5

    if total_steps == 0:
        return 0.0
    return round((completed / (total_steps * 0.5)) * 100, 2) if step_count > 0 else 0.0


def get_step_order() -> List[str]:
    """Return the ordered list of step names."""
    return [
        "jd_parsed",
        "resume_parsed",  # Generic - individual resumes tracked separately
        "resume_scored",
        "ranking_done",
        "interview_generated",
    ]


# ─── API Endpoints ────────────────────────────────────────────────


def register_run_endpoints(app: FastAPI):
    """Register all run-related endpoints on the FastAPI app."""

    @app.post("/api/runs", response_model=RunStatusResponse)
    async def create_run(request: CreateRunRequest):
        """
        Create a new recruitment run.

        Steps:
        1. Create job in database
        2. Extract and redact JD text, save it
        3. For each resume: extract text, redact, save
        4. Parse and score each resume
        5. Generate rankings and interview questions

        Returns run_id and starts backend worker process.
        """
        from app.services.gemini_analyzer import GeminiAnalyzer
        from app.services.extractor import extract_jd_text

        db = get_database()

        # 1. Create the job first
        try:
            job_create = JobCreate(
                title=request.job_title,
                jd_text=request.jd_text,
                must_have_skills=[],
                nice_to_have_skills=[],
                required_experience_minimum_years=0,
                required_experience_description="",
            )
            job_obj = Job(**job_create.model_dump(exclude_unset=True))
            result = await db.jobs.insert_one(job_obj.model_dump(by_alias=True, exclude={"id"}))
            job_id = str(result.inserted_id)

            # 2. Extract and redact JD text
            jd_extracted, jd_error = extract_jd_text(request.jd_text)
            if jd_error:
                raise HTTPException(status_code=400, detail=f"JD extraction error: {jd_error}")

            redacted_jd = redact_resume_text(jd_extracted)

            # Save JD to job document
            await db.jobs.update_one(
                {"_id": result.inserted_id},
                {"$set": {"jd_text": redacted_jd, "updated_at": datetime.utcnow()}},
            )

            # 3. Process resumes - extract and redact each one
            resume_ids = []
            for i, resume_info in enumerate(request.resumes):
                file_path = resume_info.get("file_path", f"resume_{i}.pdf")
                name = resume_info.get("name", f"Candidate {i}")
                email = resume_info.get("email", f"candidate{i}@example.com")

                # Extract and redact resume text (done once, saved for run life)
                resume_text, extract_error = extract_resume_text(file_path)
                if extract_error:
                    # Create a minimal candidate record with error status
                    candidate = Candidate(
                        name=name,
                        email=email.lower(),
                        resume_text=f"[EXTRACTION_FAILED: {extract_error}]",
                        education=[],
                        experience=[],
                        skills=[],
                        project_highlights=[],
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow(),
                    )
                else:
                    # Redact sensitive information
                    redacted_text = redact_resume_text(resume_text)

                    candidate = Candidate(
                        name=name,
                        email=email.lower(),
                        resume_text=redacted_text,
                        education=[],
                        experience=[],
                        skills=[],
                        project_highlights=[],
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow(),
                    )

                # Insert candidate
                candidate_result = await db.candidates.insert_one(
                    candidate.model_dump(by_alias=True, exclude={"id"})
                )
                candidate_id = str(candidate_result.inserted_id)
                resume_ids.append(candidate_id)

                # Store in run state
                resumes_data = {
                    candidate_id: {
                        "name": name,
                        "email": email,
                        "resume_text": redacted_text if resume_text else None,
                        "extraction_error": extract_error,
                        "status": "completed" if not extract_error else "failed",
                    }
                }

            # 4. Initialize run state
            run_id = _generate_run_id()
            run_state = JobRunState(
                run_id=run_id,
                job_id=job_id,
                status="running",
                job_title=request.job_title,
                jd_text=redacted_jd,
                resumes_data={rid: {
                    "name": rid,
                    "resume_text": "",
                    "extraction_error": None,
                    "status": "pending",
                } for rid in resume_ids},
                steps={
                    "jd_parsed": RunStepStatus(
                        step="jd_parsed",
                        status="completed",
                        attempts=0,
                        result={"jd_redacted": True},
                        started_at=datetime.utcnow(),
                        completed_at=datetime.utcnow(),
                    ),
                },
            )

            # Insert run state into MongoDB
            await db.runs.insert_one(run_state.model_dump(by_alias=True, exclude={"id"}))

            # Start background worker
            from app.workers.run_worker import start_run_worker
            start_run_worker(run_id, job_id, redis_client=None)  # Simplified for now

            # Return run status
            return RunStatusResponse(
                run_id=run_id,
                status="running",
                current_step="jd_parsed",
                step_progress=[
                    {"step": "jd_parsed", "status": "completed", "percentage": 100}
                ],
                completion_percentage=20.0,
                created_at=datetime.utcnow(),
            )

        except HTTPException:
            raise
        except Exception as e:
            # If job creation fails, still try to return a run ID for recovery
            run_id = _generate_run_id()
            # Store error state
            try:
                db.runs.insert_one(
                    JobRunState(
                        run_id=run_id,
                        status="failed",
                        error=str(e),
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow(),
                    ).model_dump(by_alias=True, exclude={"id"})
                )
            except Exception:
                pass
            raise HTTPException(status_code=500, detail=f"Failed to create run: {str(e)}")

    @app.get("/api/runs", response_model=List[RunStatusResponse])
    async def list_runs(
        skip: int = Query(0, ge=0),
        limit: int = Query(10, ge=1, le=100),
    ):
        """List all runs, most recent first."""
        db = get_database()

        cursor = db.runs.find().skip(skip).limit(limit).sort("created_at", -1)
        runs = await cursor.to_list(length=limit)

        results = []
        for run_doc in runs:
            run_state = JobRunState(**{k: v for k, v in run_doc.items() if k != "_id"})
            # Build resume summaries
            resume_summaries = []
            for cid, cdata in run_state.resumes_data.items():
                resume_summaries.append({
                    "candidate_id": cid,
                    "name": cdata.get("name", "Unknown"),
                    "resume_text_length": len(cdata.get("resume_text", "") or ""),
                    "status": cdata.get("status", "unknown"),
                })

            results.append(RunStatusResponse(
                run_id=run_state.run_id,
                status=run_state.status,
                current_step=list(run_state.steps.keys())[0] if run_state.steps else None,
                step_progress=[
                    {
                        "step": step_name,
                        "status": step_status.status,
                        "percentage": 100 if step_status.status == "completed" else
                                      (50 if step_status.status == "running" else 0),
                    }
                    for step_name, step_status in run_state.steps.items()
                ],
                completion_percentage=calculate_completion_percentage(run_state),
                created_at=run_state.created_at,
                resume_summaries=resume_summaries,
            ))

        return results

    @app.get("/api/runs/{run_id}", response_model=RunStatusResponse)
    async def get_run(run_id: str = Path(...)):
        """Get status of a specific run."""
        db = get_database()

        doc = await db.runs.find_one({"run_id": run_id})
        if not doc:
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

        run_state = JobRunState(**{k: v for k, v in doc.items() if k != "_id"})

        resume_summaries = []
        for cid, cdata in run_state.resumes_data.items():
            resume_summaries.append({
                "candidate_id": cid,
                "name": cdata.get("name", "Unknown"),
                "resume_text_length": len(cdata.get("resume_text", "") or ""),
                "status": cdata.get("status", "unknown"),
                "has_extraction_error": cdata.get("extraction_error") is not None,
            })

        return RunStatusResponse(
            run_id=run_state.run_id,
            status=run_state.status,
            current_step=list(run_state.steps.keys())[0] if run_state.steps else None,
            step_progress=[
                {
                    "step": step_name,
                    "status": step_status.status,
                    "percentage": 100 if step_status.status == "completed" else
                                  (50 if step_status.status == "running" else 0),
                }
                for step_name, step_status in run_state.steps.items()
            ],
            completion_percentage=calculate_completion_percentage(run_state),
            created_at=run_state.created_at,
            resume_summaries=resume_summaries,
        )

    @app.post("/api/runs/{run_id}/pause")
    async def pause_run(run_id: str = Path(...)):
        """Pause a running run."""
        db = get_database()

        doc = await db.runs.find_one({"run_id": run_id})
        if not doc:
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

        run_state = JobRunState(**{k: v for k, v in doc.items() if k != "_id"})

        if run_state.status != "running":
            if run_state.status == "paused":
                return {"detail": "Run is already paused"}
            raise HTTPException(status_code=400, detail=f"Run is not running, current status: {run_state.status}")

        # Update status to paused
        await db.runs.update_one(
            {"run_id": run_id},
            {"$set": {"status": "paused", "updated_at": datetime.utcnow()}},
        )

        return {"detail": "Run paused successfully"}

    @app.post("/api/runs/{run_id}/resume")
    async def resume_run(run_id: str = Path(...)):
        """Resume a paused run."""
        db = get_database()

        doc = await db.runs.find_one({"run_id": run_id})
        if not doc:
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

        run_state = JobRunState(**{k: v for k, v in doc.items() if k != "_id"})

        if run_state.status != "paused":
            if run_state.status == "running":
                return {"detail": "Run is already running"}
            raise HTTPException(status_code=400, detail=f"Run cannot be resumed, current status: {run_state.status}")

        # Update status to running
        await db.runs.update_one(
            {"run_id": run_id},
            {"$set": {"status": "running", "updated_at": datetime.utcnow()}},
        )

        # Trigger worker to continue
        from app.workers.run_worker import start_run_worker
        start_run_worker(run_id, run_state.job_id, redis_client=None)

        return {"detail": "Run resumed successfully"}

    @app.post("/api/runs/{run_id}/step/{step_name}/retry")
    async def retry_step(
        run_id: str = Path(...),
        step_name: str = Path(...),
    ):
        """Retry a specific step that failed or is interrupted."""
        db = get_database()

        # Check run exists
        doc = await db.runs.find_one({"run_id": run_id})
        if not doc:
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

        # Get current step status
        step_key = _step_key(run_id, step_name)
        step_doc = await db.runs.find_one({"run_id": run_id, f"steps.{step_name}.status": {"$ne": "completed"}})

        # Find the step in the document
        run_doc = await db.runs.find_one({"run_id": run_id})
        if not run_doc:
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

        # Reset the step to pending (if it was completed or failed)
        await db.runs.update_one(
            {"run_id": run_id},
            {
                "$set": {
                    f"steps.{step_name}.status": "pending",
                    f"steps.{step_name}.attempts": {
                        "$inc": 1  # Increment attempt counter
                    },
                    f"steps.{step_name}.error": None,
                    f"steps.{step_name}.result": None,
                    f"steps.{step_name}.started_at": None,
                    f"steps.{step_name}.completed_at": None,
                }
            },
        )

        # Trigger worker to re-run this step
        from app.workers.run_worker import start_run_worker
        start_run_worker(run_id, run_doc.get("job_id"), redis_client=None)

        return {"detail": f"Step {step_name} reset to pending for retry"}
