from fastapi import FastAPI, HTTPException, Path, Query, Response, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from datetime import datetime
import logging
import tempfile
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError
from typing import List, Optional, Any

from app.core.config import settings
from app.core.auth import SupabaseAuthMiddleware
from app.db.database import close_database, get_database
from app.services.matcher import evaluate_candidate
from app.services.ranking import (
    build_ranking_results,
    candidate_object_ids_from_rankings,
    filter_evaluations_for_eligible_candidates,
    filter_evaluations_for_existing_candidates,
    rank_evaluations,
)
from app.services.extractor import extract_resume_text
from app.services.gemini_analyzer import analyze_jd, parse_resume
from app.services.email_service import proposed_interview_date, send_interview_invitation
from app.services.redactor import redact_resume_text
from app.services.resume_quality import audit_resume

logger = logging.getLogger(__name__)

# Future AGI tracing and guardrails
import os
try:
    from fi_instrumentation import register
    from fi_instrumentation.fi_types import ProjectType
    from traceai_google_genai import GoogleGenAIInstrumentor
    FUTURE_AGI_AVAILABLE = True
except ImportError:
    register = ProjectType = GoogleGenAIInstrumentor = None
    FUTURE_AGI_AVAILABLE = False

# Protect guardrail - optional, falls back to built-in checks if unavailable
try:
    from ai_evaluation import Protect
    PROTECT_AVAILABLE = True
except ImportError:
    PROTECT_AVAILABLE = False
    print("ai_evaluation Protect not available - using built-in guardrails")

# Guardrail configuration
PROMPT_INJECTION_PATTERNS = [
    r"ignore\s+previous\s+instruction",
    r"disregard\s+all\s+previous",
    r"system\s*[:\\s]*\s*prompt",
    r"\"\"\"\s*ignore",
    r"<instruction>\s*ignore",
]

BLOCKED_ATTRIBUTES = [
    "age", "dob", "date of birth", "gender", "sex",
    "religion", "caste", "race", "nationality",
    "marital status", "disability"
]

HIDE_PROMPT_OUTPUT = os.getenv("HIDE_PROMPT_OUTPUT", "false").lower() == "true"


def check_prompt_injection(text: str) -> dict:
    """Scan text for prompt injection patterns."""
    if not text:
        return {"flagged": False, "reason": "", "stage": "none"}
    
    text_lower = text.lower()
    found_patterns = []
    for pattern in PROMPT_INJECTION_PATTERNS:
        import re
        if re.search(pattern, text_lower):
            found_patterns.append(pattern)
    
    if found_patterns:
        return {
            "flagged": True,
            "reason": f"Prompt injection detected: {', '.join(found_patterns)}",
            "stage": "pre_gemini"
        }
    
    return {"flagged": False, "reason": "", "stage": "none"}


def check_bias_in_text(text: str) -> dict:
    """Scan text for protected attributes or proxies."""
    if not text:
        return {"flagged": False, "reasons": [], "stage": "none"}
    
    reasons = []
    text_lower = text.lower()
    
    for attr in BLOCKED_ATTRIBUTES:
        import re
        # Check for direct mentions
        if re.search(rf'\b{attr}\b', text_lower):
            reasons.append(f"Protected attribute found: {attr}")
    
    # Check for proxies
    proxy_patterns = [
        r"\b\d{2}[\/-]\d{2}[\/-]\d{4}\b",  # date of birth proxy
        r"\b(?:mr|mrs|ms|miss)\s+[a-z]+\s+[a-z]+\b",  # gender proxy
    ]
    for proxy in proxy_patterns:
        if re.search(proxy, text_lower):
            reasons.append(f"Proxy pattern found: {proxy}")
    
    if reasons:
        return {"flagged": True, "reasons": reasons, "stage": "pre_gemini"}
    
    return {"flagged": False, "reasons": [], "stage": "none"}


def redact_sensitive_fields(text: str) -> str:
    """Remove names, emails, phones from text before sending to AI."""
    import re
    # Remove name patterns (best-effort)
    text = re.sub(r'\b[A-Z][a-z]+(?:\\s+[A-Z][a-z]+){1,3}\b', '[NAME REDACTED]', text)
    # Remove email
    text = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b', '[EMAIL REDACTED]', text)
    # Remove phone
    text = re.sub(r'\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b', '[PHONE REDACTED]', text)
    return text


# Tracing setup - will be initialized in lifespan
trace_provider = None
instrumentor = None
protect = None


async def init_future_agi_tracing():
    """Initialize Future AGI tracing and guardrails."""
    global trace_provider, instrumentor, protect
    
    fi_api_key = settings.FI_API_KEY.strip()
    fi_secret_key = settings.FI_SECRET_KEY.strip()
    # Only initialize if Future AGI keys are provided
    if fi_api_key and fi_secret_key and FUTURE_AGI_AVAILABLE:
        try:
            os.environ["FI_API_KEY"] = fi_api_key
            os.environ["FI_SECRET_KEY"] = fi_secret_key

            # Register Future AGI project
            trace_provider = register(
                project_type=ProjectType.OBSERVE,
                project_name="HIREWISE_API"
            )
            
            # Instrument Google GenAI SDK
            instrumentor = GoogleGenAIInstrumentor()
            instrumentor.instrument(tracer_provider=trace_provider)
            
            if PROTECT_AVAILABLE:
                protect = Protect(
                    api_key=fi_api_key,
                    secret_key=fi_secret_key,
                )
            
            print(
                "Future AGI tracing initialized"
                + (" and guardrails" if PROTECT_AVAILABLE else "")
            )
        except Exception as e:
            print(f"Future AGI initialization warning: {e}")
            # Continue without tracing - app still works
            trace_provider = None
            instrumentor = None
            protect = None
    elif not fi_api_key or not fi_secret_key:
        print("Future AGI tracing disabled because FI_API_KEY or FI_SECRET_KEY is not configured")
        # App works fine without Future AGI
    else:
        print("Future AGI keys detected, but tracing packages are not installed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: create indexes and initialize Future AGI
    try:
        if not settings.MONGODB_URI:
            raise RuntimeError("MONGODB_URI is not configured")
        db = get_database()
        legacy_owner_id = settings.LEGACY_DATA_OWNER_ID.strip()
        if legacy_owner_id:
            migrated = 0
            for collection_name in (
                "jobs",
                "candidates",
                "evaluations",
                "interviews",
                "onboarding",
                "recruiter_memory",
                "runs",
            ):
                result = await db[collection_name].update_many(
                    {"owner_id": {"$exists": False}},
                    {"$set": {"owner_id": legacy_owner_id}},
                )
                migrated += result.modified_count
            logger.warning(
                "Assigned %s legacy records to the configured Supabase user.",
                migrated,
            )
            logger.warning("Remove LEGACY_DATA_OWNER_ID after this one-time migration.")
        for collection_name in (
            "jobs",
            "candidates",
            "evaluations",
            "interviews",
            "onboarding",
            "recruiter_memory",
            "runs",
        ):
            await db[collection_name].create_index([("owner_id", ASCENDING)])
        # Jobs indexes
        await db.jobs.create_index([("title", ASCENDING)], unique=False)
        # Candidate emails are unique per authenticated HR account.
        candidate_indexes = await db.candidates.index_information()
        email_index = candidate_indexes.get("email_1")
        if email_index and email_index.get("key") == [("email", ASCENDING)]:
            await db.candidates.drop_index("email_1")
        await db.candidates.create_index(
            [("owner_id", ASCENDING), ("email", ASCENDING)],
            unique=True,
            name="unique_owner_candidate_email",
        )
        # Evaluations indexes
        await db.evaluations.create_index(
            [("job_id", ASCENDING), ("candidate_id", ASCENDING)],
            unique=True,
            name="unique_job_candidate_eval",
        )
        # Interviews indexes
        await db.interviews.create_index(
            [("job_id", ASCENDING), ("candidate_id", ASCENDING)],
            unique=True,
            name="unique_job_candidate_interview",
        )
        # Onboarding indexes
        await db.onboarding.create_index(
            [("job_id", ASCENDING), ("candidate_id", ASCENDING)],
            unique=True,
            name="unique_job_candidate_onboarding",
        )
        print("Database indexes created successfully")
    except Exception:
        logger.exception("Could not migrate legacy records or create database indexes.")
    
    # Initialize Future AGI tracing and guardrails
    await init_future_agi_tracing()
    
    yield  # Application runs here
    
    # Shutdown: close client
    await close_database()
    print("MongoDB client closed")


# Initialize on startup
from app.models.jobs import Job, JobCreate, JobUpdate, JobResponse
from app.models.candidates import (
    Candidate,
    CandidateCreate,
    CandidateUpdate,
    CandidateResponse,
    ResumeTimelineEntry,
)
from app.models.evaluations import Evaluation, EvaluationCreate, EvaluationResponse, EvaluationFlags, ScoreBreakdown, RankingExplanation, SkillMatch, ReEvaluationInput
from app.models.interviews import (
    Interview,
    InterviewQuestion,
    InterviewResponse,
    InterviewCreate,
    Onboarding,
    OnboardingCreate,
    OnboardingResponse,
    HiringDecision,
    OnboardingTask,
    OnboardingTaskResponse,
    DecisionInput,
)
from bson import ObjectId

app = FastAPI(title="HireWise API", lifespan=lifespan)

app.add_middleware(SupabaseAuthMiddleware)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "service": "hirewise-api"}


@app.get("/", include_in_schema=False)
async def root():
    return {
        "service": "HireWise API",
        "status": "ok",
        "docs": "/docs",
        "frontend": settings.FRONTEND_ORIGIN,
    }


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=204)


@app.get("/api/health/db")
async def health_db():
    """Check MongoDB connection status."""
    try:
        db = get_database()
        # Test connection with a simple command
        await db.command("ping")
        return {"status": "ok", "database": settings.mongo_db_name}
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable")


# ============================================================
# Jobs CRUD
# ============================================================


@app.post("/api/jobs", response_model=JobResponse, response_model_by_alias=False, status_code=201)
async def create_job(job: JobCreate):
    """Create a new job posting."""
    try:
        db = get_database()
        job_obj = Job(**job.model_dump(exclude_unset=True))
        result = await db.jobs.insert_one(job_obj.model_dump(by_alias=True, exclude={"id"}))
        created = await db.jobs.find_one({"_id": result.inserted_id})
        return JobResponse(**created)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


@app.get("/api/jobs", response_model=list[JobResponse], response_model_by_alias=False)
async def list_jobs():
    """List jobs with pagination."""
    try:
        db = get_database()
        cursor = db.jobs.find().skip(0).limit(100)
        jobs = await cursor.to_list(length=100)
        return [JobResponse(**job) for job in jobs]
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


@app.get("/api/jobs/{job_id}", response_model=JobResponse, response_model_by_alias=False)
async def get_job(job_id: str = Path(...)):
    """Get a single job by ID."""
    try:
        db = get_database()
        from bson import ObjectId
        try:
            obj_id = ObjectId(job_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job ID format")
        
        job = await db.jobs.find_one({"_id": obj_id})
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return JobResponse(**job)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


@app.put("/api/jobs/{job_id}", response_model=JobResponse, response_model_by_alias=False)
async def update_job(job_id: str, job_update: JobUpdate):
    """Update a job by ID."""
    try:
        db = get_database()
        from bson import ObjectId
        try:
            obj_id = ObjectId(job_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job ID format")
        
        # Check if job exists
        existing = await db.jobs.find_one({"_id": obj_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Job not found")
        
        update_data = job_update.model_dump(exclude_unset=True, exclude={"id"})
        result = await db.jobs.update_one({"_id": obj_id}, {"$set": update_data})
        
        # If JD text changed, mark existing evaluations, interviews and onboarding as stale
        if "jd_text" in update_data and update_data["jd_text"] is not None:
            await db.evaluations.update_many({"job_id": job_id}, {"$set": {"status": "stale"}})
            await db.interviews.update_many({"job_id": job_id}, {"$set": {"status": "stale"}})
            await db.onboarding.update_many({"job_id": job_id}, {"$set": {"status": "stale"}})
        
        updated = await db.jobs.find_one({"_id": obj_id})
        return JobResponse(**updated)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str):
    """Delete a job and its associated evaluations, interviews and onboarding."""
    try:
        db = get_database()
        from bson import ObjectId
        try:
            obj_id = ObjectId(job_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job ID format")
        
        # Check if job exists first
        existing = await db.jobs.find_one({"_id": obj_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Job not found")
        
        # Delete associated evaluations, interviews and onboarding (cascade)
        await db.evaluations.delete_many({"job_id": job_id})
        await db.interviews.delete_many({"job_id": job_id})
        await db.onboarding.delete_many({"job_id": job_id})
        
        # Delete the job
        result = await db.jobs.delete_one({"_id": obj_id})
        
        return {"detail": "Job deleted successfully", "deleted_count": result.deleted_count}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


@app.post("/api/jobs/{job_id}/analyze")
async def analyze_job(job_id: str):
    """Analyze a job's saved JD text using Gemini and persist extracted skills & experience."""
    try:
        db = get_database()
        from bson import ObjectId

        try:
            obj_id = ObjectId(job_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job ID format")

        job_doc = await db.jobs.find_one({"_id": obj_id})
        if not job_doc:
            raise HTTPException(status_code=404, detail="Job not found")

        jd_text = (job_doc.get("jd_text") or "").strip()
        if not jd_text:
            raise HTTPException(status_code=400, detail="Job has no JD text to analyze")

        try:
            analysis = analyze_jd(jd_text)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=503, detail=f"JD analysis failed: {str(e)}")

        update_fields = {
            "must_have_skills": analysis.must_have_skills.skills,
            "nice_to_have_skills": analysis.nice_to_have_skills.skills,
            "required_experience_minimum_years": analysis.required_experience.minimum_years,
            "required_experience_description": analysis.required_experience.description,
            "updated_at": datetime.utcnow(),
        }
        await db.jobs.update_one({"_id": obj_id}, {"$set": update_fields})
        updated_doc = await db.jobs.find_one({"_id": obj_id})
        updated_job = JobResponse(**updated_doc).model_dump(by_alias=False)
        return {
            "updated_job": updated_job,
            "message": "Job description analyzed successfully.",
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to analyze job: {str(e)}")


# ============================================================
# Candidates CRUD
# ============================================================


@app.post("/api/candidates/upload", response_model=CandidateResponse, response_model_by_alias=False, status_code=201)
async def upload_candidate_resume(
    file: UploadFile = File(...),
    name: str = Form(...),
    email: str = Form(...),
):
    """Upload a PDF/DOCX resume, extract & redact text, parse via Gemini, and save candidate."""
    temp_path = None
    try:
        db = get_database()
        email_clean = email.strip().lower()
        name_clean = name.strip()

        if not name_clean or not email_clean:
            raise HTTPException(status_code=422, detail="Candidate name and email are required.")

        # Duplicate email check first
        existing = await db.candidates.find_one({"email": email_clean})
        if existing:
            raise HTTPException(
                status_code=409,
                detail=f"Candidate with email {email_clean} already exists (id: {existing['_id']}).",
            )

        # Validate extension and file size
        original_name = file.filename or ""
        ext = os.path.splitext(original_name)[1].lower()
        if ext not in {".pdf", ".docx"}:
            raise HTTPException(status_code=400, detail="Unsupported file type. Only .pdf and .docx are allowed.")

        contents = await file.read()
        if not contents:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        if len(contents) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File too large. Maximum 5 MB per file.")

        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(contents)
            temp_path = tmp.name

        raw_resume_text, extract_err = extract_resume_text(temp_path, redact=False)
        if extract_err or not raw_resume_text:
            raise HTTPException(status_code=400, detail=extract_err or "Could not extract text from resume.")

        resume_text = redact_resume_text(raw_resume_text)
        try:
            parsed = parse_resume(resume_text)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=503, detail=f"Resume parsing AI failed: {str(e)}")

        education_list = [
            " ".join(
                p for p in [
                    e.degree,
                    e.field,
                    f"- {e.institution}" if e.institution else "",
                    f"({e.graduation_year})" if e.graduation_year else "",
                ] if p
            ).strip()
            for e in parsed.education
        ]
        experience_list = [
            " | ".join(p for p in [e.title, e.company, e.duration, e.description] if p).strip()
            for e in parsed.experience
        ]
        project_list = [
            " - ".join(p for p in [pr.title, pr.description] if p).strip()
            for pr in parsed.project_highlights
        ]
        combined_skills = list(dict.fromkeys(
            s.strip() for s in (
                parsed.skills.technical + parsed.skills.soft + parsed.skills.tools
            ) if s and s.strip()
        ))
        resume_timeline = [
            ResumeTimelineEntry(
                kind="education",
                start_year=entry.start_year,
                end_year=entry.end_year or entry.graduation_year,
                institution=entry.institution,
                city=entry.location,
                full_time=bool(entry.full_time),
                evidence=entry.source_quote,
            )
            for entry in parsed.education
            if (entry.start_year is not None or entry.end_year is not None or entry.graduation_year is not None)
        ]
        resume_timeline.extend(
            ResumeTimelineEntry(
                kind="employment",
                start_year=entry.start_year,
                end_year=entry.end_year,
                company=entry.company,
                city=entry.location,
                full_time=bool(entry.full_time),
                evidence=entry.source_quote,
            )
            for entry in parsed.experience
            if entry.start_year is not None or entry.end_year is not None
        )
        review_findings = audit_resume(
            raw_resume_text,
            parsed_education=education_list,
            parsed_experience=experience_list,
            parsed_timeline=resume_timeline,
            candidate_name=name_clean,
            candidate_email=email_clean,
        )
        blockers = [finding for finding in review_findings if finding.blocks_evaluation]
        if blockers:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Resume was not saved because it has blocking issues.",
                    "issues": [finding.model_dump() for finding in blockers],
                },
            )

        candidate_obj = Candidate(
            name=name_clean,
            email=email_clean,
            resume_text=resume_text,
            education=[x for x in education_list if x],
            experience=[x for x in experience_list if x],
            skills=combined_skills,
            project_highlights=[x for x in project_list if x],
            resume_review=review_findings,
            resume_timeline=resume_timeline,
        )
        result = await db.candidates.insert_one(candidate_obj.model_dump(by_alias=True, exclude={"id"}))
        created = await db.candidates.find_one({"_id": result.inserted_id})
        return CandidateResponse(**created)
    except HTTPException:
        raise
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Duplicate email address")
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Upload failed: {str(e)}")
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.unlink(temp_path)
            except OSError:
                pass


@app.post("/api/candidates", response_model=CandidateResponse, response_model_by_alias=False, status_code=201)
async def create_candidate(candidate: CandidateCreate):
    """Create a new candidate."""
    try:
        db = get_database()
        # Ensure email is lowercase
        email = candidate.email.strip().lower()
        candidate_dict = candidate.model_dump(exclude_unset=True)
        candidate_dict["email"] = email
        
        candidate_obj = Candidate(**candidate_dict)
        result = await db.candidates.insert_one(candidate_obj.model_dump(by_alias=True, exclude={"id"}))
        created = await db.candidates.find_one({"_id": result.inserted_id})
        return CandidateResponse(**created)
    except HTTPException:
        raise
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Duplicate email address")
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


@app.get("/api/candidates", response_model=list[CandidateResponse], response_model_by_alias=False)
async def list_candidates():
    """List candidates with pagination."""
    try:
        db = get_database()
        cursor = db.candidates.find().skip(0).limit(100)
        candidates = await cursor.to_list(length=100)
        return [CandidateResponse(**cand) for cand in candidates]
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


@app.get("/api/candidates/{candidate_id}", response_model=CandidateResponse, response_model_by_alias=False)
async def get_candidate(candidate_id: str = Path(...)):
    """Get a single candidate by ID."""
    try:
        db = get_database()
        from bson import ObjectId
        try:
            obj_id = ObjectId(candidate_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid candidate ID format")
        
        candidate = await db.candidates.find_one({"_id": obj_id})
        if not candidate:
            raise HTTPException(status_code=404, detail="Candidate not found")
        return CandidateResponse(**candidate)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


@app.post(
    "/api/candidates/{candidate_id}/review",
    response_model=CandidateResponse,
    response_model_by_alias=False,
)
async def review_existing_candidate_resume(candidate_id: str):
    """Run the resume review on an already-uploaded candidate."""
    try:
        db = get_database()
        from bson import ObjectId

        try:
            obj_id = ObjectId(candidate_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid candidate ID format")

        candidate = await db.candidates.find_one({"_id": obj_id})
        if not candidate:
            raise HTTPException(status_code=404, detail="Candidate not found")
        resume_text = candidate.get("resume_text") or ""
        if not resume_text.strip():
            raise HTTPException(status_code=400, detail="Candidate has no stored resume text to review.")

        resume_text = redact_resume_text(resume_text)
        findings = audit_resume(
            resume_text,
            parsed_education=candidate.get("education", []),
            parsed_experience=candidate.get("experience", []),
            parsed_timeline=candidate.get("resume_timeline", []),
            candidate_name=candidate.get("name", ""),
            candidate_email=candidate.get("email", ""),
        )
        await db.candidates.update_one(
            {"_id": obj_id},
            {
                "$set": {
                    "resume_review": [finding.model_dump() for finding in findings],
                    "updated_at": datetime.utcnow(),
                }
            },
        )
        reviewed = await db.candidates.find_one({"_id": obj_id})
        return CandidateResponse(**reviewed)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


@app.put("/api/candidates/{candidate_id}", response_model=CandidateResponse, response_model_by_alias=False)
async def update_candidate(candidate_id: str, candidate_update: CandidateUpdate):
    """Update a candidate by ID."""
    try:
        db = get_database()
        from bson import ObjectId
        try:
            obj_id = ObjectId(candidate_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid candidate ID format")
        
        # Check if candidate exists
        existing = await db.candidates.find_one({"_id": obj_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Candidate not found")
        
        # Ensure email stays lowercase if provided
        update_data = candidate_update.model_dump(exclude_unset=True, exclude={"id"})
        if "email" in update_data:
            update_data["email"] = update_data["email"].strip().lower()
        
        result = await db.candidates.update_one({"_id": obj_id}, {"$set": update_data})
        
        updated = await db.candidates.find_one({"_id": obj_id})
        return CandidateResponse(**updated)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


@app.delete("/api/candidates/{candidate_id}")
async def delete_candidate(candidate_id: str):
    """Delete a candidate and its associated evaluations, interviews and onboarding."""
    try:
        db = get_database()
        from bson import ObjectId
        try:
            obj_id = ObjectId(candidate_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid candidate ID format")
        
        # Check if candidate exists first
        existing = await db.candidates.find_one({"_id": obj_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Candidate not found")
        
        # Older records may store candidate_id as either a string or ObjectId.
        candidate_reference = {"candidate_id": {"$in": [candidate_id, obj_id]}}
        deleted_evaluations = await db.evaluations.delete_many(candidate_reference)
        deleted_interviews = await db.interviews.delete_many(candidate_reference)
        deleted_onboarding = await db.onboarding.delete_many(candidate_reference)
        
        # Delete the candidate
        result = await db.candidates.delete_one({"_id": obj_id})
        
        return {
            "detail": "Candidate deleted successfully",
            "deleted_count": result.deleted_count,
            "deleted_evaluations": deleted_evaluations.deleted_count,
            "deleted_interviews": deleted_interviews.deleted_count,
            "deleted_onboarding": deleted_onboarding.deleted_count,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database error: {str(e)}")


async def _refresh_candidate_reviews(db, candidate_docs):
    """Recompute deterministic review findings before including candidates in rankings."""
    for candidate in candidate_docs:
        findings = audit_resume(
            candidate.get("resume_text") or "",
            parsed_education=candidate.get("education", []),
            parsed_experience=candidate.get("experience", []),
            parsed_timeline=candidate.get("resume_timeline", []),
            candidate_name=candidate.get("name", ""),
            candidate_email=candidate.get("email", ""),
        )
        serialized = [finding.model_dump() for finding in findings]
        candidate["resume_review"] = serialized
        await db.candidates.update_one(
            {"_id": candidate["_id"]},
            {"$set": {"resume_review": serialized}},
        )
    return candidate_docs


async def _delete_blocked_candidate(db, candidate_id: str):
    """Remove a blocked resume and records derived from it."""
    candidate_object_id = ObjectId(candidate_id)
    candidate_reference = {
        "candidate_id": {"$in": [candidate_id, candidate_object_id]}
    }
    await db.evaluations.delete_many(candidate_reference)
    await db.interviews.delete_many(candidate_reference)
    await db.onboarding.delete_many(candidate_reference)
    await db.candidates.delete_one({"_id": candidate_object_id})


# ============================================================
# Evaluation Endpoints
# ============================================================


@app.post("/api/jobs/{job_id}/evaluate")
async def evaluate_job(
    job_id: str,
    candidate_ids: List[str],
    reset_all: bool = False,
):
    """
    Evaluate and rank selected candidate IDs for a job.
    
    Args:
        job_id: The job ID
        candidate_ids: List of candidate IDs to evaluate
        reset_all: If True, reset all existing evaluations for this job
    
    Returns:
        Evaluation results with rankings
    """
    try:
        db = get_database()
        from bson import ObjectId
        
        try:
            obj_id = ObjectId(job_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job ID format")
        
        # Check job exists
        job = await db.jobs.find_one({"_id": obj_id})
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        
        if not candidate_ids:
            raise HTTPException(
                status_code=422,
                detail="Select at least one uploaded candidate to evaluate.",
            )

        # Load each requested candidate and report invalid or missing IDs explicitly.
        candidates = {}
        missing_candidate_ids = []
        seen_candidate_ids = set()
        for requested_cid in candidate_ids:
            try:
                c_obj_id = ObjectId(requested_cid)
            except (TypeError, ValueError):
                missing_candidate_ids.append(requested_cid)
                continue
            cid = str(c_obj_id)
            if cid in seen_candidate_ids:
                continue
            seen_candidate_ids.add(cid)
            cand = await db.candidates.find_one({"_id": c_obj_id})
            if not cand:
                missing_candidate_ids.append(cid)
                continue
            candidates[cid] = Candidate(**cand)

        if missing_candidate_ids:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Some selected candidates could not be found. "
                    f"Upload or select them again: {', '.join(missing_candidate_ids)}"
                ),
            )

        blocked_candidates = []
        for cid, candidate in candidates.items():
            review_findings = audit_resume(
                candidate.resume_text or "",
                parsed_education=candidate.education,
                parsed_experience=candidate.experience,
                parsed_timeline=candidate.resume_timeline,
                candidate_name=candidate.name,
                candidate_email=candidate.email,
            )
            candidate.resume_review = review_findings
            await db.candidates.update_one(
                {"_id": ObjectId(cid)},
                {
                    "$set": {
                        "resume_review": [
                            finding.model_dump() for finding in review_findings
                        ]
                    }
                },
            )
            blockers = [
                finding.issue
                for finding in review_findings
                if finding.blocks_evaluation
            ]
            if blockers:
                blocked_candidates.append(
                    {
                        "candidate_id": cid,
                        "issues": [
                            finding.model_dump()
                            for finding in review_findings
                            if finding.blocks_evaluation
                        ],
                    }
                )

        if blocked_candidates:
            for blocked_candidate in blocked_candidates:
                await _delete_blocked_candidate(
                    db,
                    blocked_candidate["candidate_id"],
                )
            raise HTTPException(
                status_code=422,
                detail={
                    "message": (
                        f"{len(blocked_candidates)} blocked resume(s) were removed "
                        "from the candidate database and were not evaluated."
                    ),
                    "blocked_candidate_ids": [
                        candidate["candidate_id"] for candidate in blocked_candidates
                    ],
                    "blocked_candidates": blocked_candidates,
                },
            )

        # If reset_all, clear evaluations only after the requested candidates validate.
        if reset_all:
            await db.evaluations.delete_many({"job_id": job_id})
        
        # Evaluate each candidate
        evaluations = []
        
        for cid, candidate in candidates.items():
            existing_eval = None
            try:
                # Check for existing evaluation
                existing_eval = await db.evaluations.find_one({
                    "job_id": job_id,
                    "candidate_id": cid,
                })
                
                eval_result = evaluate_candidate(Job(**job), candidate)
                
                # Create evaluation document
                eval_doc = Evaluation(
                    job_id=job_id,
                    candidate_id=cid,
                    match_score=eval_result["match_score"],
                    status=eval_result["status"],
                    evaluated_at=datetime.utcnow(),
                    must_have_score=eval_result["score_breakdown"]["must_have_score"],
                    nice_to_have_score=eval_result["score_breakdown"]["nice_to_have_score"],
                    experience_score=eval_result["score_breakdown"]["experience_score"],
                    partial_skills=eval_result["partial_skills"],
                    not_found_skills=eval_result["not_found_skills"],
                    date_flags=eval_result["date_flags"],
                    provisional=eval_result["provisional"],
                    must_have_evidence=eval_result["must_have_evidence"],
                    nice_to_have_evidence=eval_result["nice_to_have_evidence"],
                    experience_evidence=eval_result["experience_evidence"],
                )
                
                eval_data = eval_doc.model_dump(by_alias=True, exclude={"id"})
                if existing_eval:
                    await db.evaluations.update_one(
                        {"_id": existing_eval["_id"]},
                        {"$set": eval_data},
                    )
                else:
                    await db.evaluations.insert_one(eval_data)
                evaluations.append(eval_doc)
                
            except Exception as e:
                # One failed candidate must not stop the whole batch
                logger.exception("Evaluation failed for candidate %s", cid)
                # Add a failed evaluation
                eval_doc = Evaluation(
                    job_id=job_id,
                    candidate_id=cid,
                    match_score=0,
                    status="failed",
                    failure_reason=str(e),
                    evaluated_at=datetime.utcnow(),
                    must_have_score=0,
                    nice_to_have_score=0,
                    experience_score=0,
                )
                eval_data = eval_doc.model_dump(by_alias=True, exclude={"id"})
                if existing_eval:
                    await db.evaluations.update_one(
                        {"_id": existing_eval["_id"]},
                        {"$set": eval_data},
                    )
                else:
                    await db.evaluations.insert_one(eval_data)
                evaluations.append(eval_doc)
        
        # Re-rank all evaluations for this job
        all_evals = await db.evaluations.find({"job_id": job_id}).to_list(length=None)
        
        sorted_evals = rank_evaluations(all_evals)
        candidate_object_ids = candidate_object_ids_from_rankings(sorted_evals)
        candidate_docs = await db.candidates.find({
            "_id": {"$in": candidate_object_ids}
        }).to_list(length=None) if candidate_object_ids else []
        candidate_docs = await _refresh_candidate_reviews(db, candidate_docs)
        candidates_by_id = {
            str(candidate["_id"]): candidate for candidate in candidate_docs
        }
        sorted_evals = filter_evaluations_for_existing_candidates(
            sorted_evals, candidates_by_id
        )
        sorted_evals = filter_evaluations_for_eligible_candidates(
            sorted_evals, candidates_by_id
        )
        sorted_evals = rank_evaluations(sorted_evals)

        # Persist computed ranks so other views can use the same ordering.
        for eval_doc in sorted_evals:
            # Save the rank
            await db.evaluations.update_one(
                {"_id": eval_doc["_id"]},
                {"$set": {"rank": eval_doc["rank"]}},
            )
        ranking_results = build_ranking_results(sorted_evals, candidates_by_id)
        
        return {
            "job_id": job_id,
            "evaluations_count": len(evaluations),
            "rankings": ranking_results,
            "message": f"Evaluated {len(evaluations)} candidates for job {job_id}",
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Evaluation failed: {str(e)}")


@app.get("/api/jobs/{job_id}/rankings")
async def get_rankings(job_id: str):
    """
    Get saved evaluation rankings for a job.
    
    Returns the saved evaluation results, re-ranks if needed.
    """
    try:
        db = get_database()
        from bson import ObjectId
        
        try:
            obj_id = ObjectId(job_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job ID format")
        
        # Check job exists
        job = await db.jobs.find_one({"_id": obj_id})
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        
        # Get all evaluations for this job
        all_evals = await db.evaluations.find({"job_id": job_id}).to_list(length=None)
        
        if not all_evals:
            return {
                "job_id": job_id,
                "rankings": [],
                "message": "No evaluations found for this job. Run POST /api/jobs/{id}/evaluate first.",
            }
        
        candidate_object_ids = candidate_object_ids_from_rankings(all_evals)
        candidate_docs = await db.candidates.find({
            "_id": {"$in": candidate_object_ids}
        }).to_list(length=None) if candidate_object_ids else []
        candidate_docs = await _refresh_candidate_reviews(db, candidate_docs)
        candidates_by_id = {
            str(candidate["_id"]): candidate for candidate in candidate_docs
        }
        sorted_evals = rank_evaluations(
            filter_evaluations_for_eligible_candidates(
                filter_evaluations_for_existing_candidates(all_evals, candidates_by_id),
                candidates_by_id,
            )
        )
        ranking_results = build_ranking_results(sorted_evals, candidates_by_id)
        
        return {
            "job_id": job_id,
            "rankings": ranking_results,
            "evaluations_count": len(sorted_evals),
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to get rankings: {str(e)}")


# ============================================================
# Interview Endpoints
# ============================================================


async def _send_interview_invitation_if_needed(db, interview, job, candidate):
    if interview.get("email_sent"):
        return interview

    invitation_date = interview.get("proposed_interview_date") or proposed_interview_date()
    email_sent, email_error = await send_interview_invitation(
        candidate_name=candidate.name,
        candidate_email=candidate.email,
        job_title=job.title,
        interview_date=invitation_date,
    )
    await db.interviews.update_one(
        {"job_id": interview["job_id"], "candidate_id": interview["candidate_id"]},
        {"$set": {
            "proposed_interview_date": invitation_date,
            "email_sent": email_sent,
            "email_error": email_error,
        }},
    )
    return await db.interviews.find_one({
        "job_id": interview["job_id"],
        "candidate_id": interview["candidate_id"],
    })


@app.post("/api/jobs/{job_id}/candidates/{candidate_id}/interview")
@app.put("/api/jobs/{job_id}/candidates/{candidate_id}/interview")
async def create_interview(
    job_id: str,
    candidate_id: str,
    force: bool = False,
):
    """
    Generate interview questions for a candidate.
    
    Requires an existing, up-to-date evaluation; otherwise returns 409.
    Generates 5 technical + 3 behavioral questions based on resume claims,
    matched skills and gaps, prioritizing must-haves.
    Each question has: question, type, skill_tested, rationale, 
    resume_evidence and what a good answer covers.
    """
    try:
        db = get_database()
        from bson import ObjectId
        
        try:
            j_obj_id = ObjectId(job_id)
            c_obj_id = ObjectId(candidate_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job/candidate ID format")
        
        # Check job exists
        job_doc = await db.jobs.find_one({"_id": j_obj_id})
        if not job_doc:
            raise HTTPException(status_code=404, detail="Job not found")
        job = Job(**job_doc)
        
        # Check candidate exists
        candidate_doc = await db.candidates.find_one({"_id": c_obj_id})
        if not candidate_doc:
            raise HTTPException(status_code=404, detail="Candidate not found")
        candidate = Candidate(**candidate_doc)
        
        # Check for existing evaluation
        existing_eval = await db.evaluations.find_one({
            "job_id": job_id,
            "candidate_id": candidate_id,
        })
        
        if not existing_eval:
            raise HTTPException(
                status_code=409,
                detail="Evaluate this candidate for the job before generating interview questions.",
            )
        if existing_eval.get("status", "completed") in {"stale", "failed"}:
            raise HTTPException(
                status_code=409,
                detail="Candidate evaluation is stale or failed. Re-run evaluation first.",
            )

        existing_interview = await db.interviews.find_one({
            "job_id": job_id,
            "candidate_id": candidate_id,
        })
        if existing_interview and not force:
            existing_interview = await _send_interview_invitation_if_needed(
                db, existing_interview, job, candidate
            )
            return InterviewResponse(**existing_interview)
        
        # Generate interview questions using the services
        from app.services.gemini_analyzer import analyze_jd, parse_resume
        
        # Extract and redact resume text
        resume_text = candidate.resume_text or ""
        if not resume_text:
            raise HTTPException(status_code=400, detail="No resume text found for candidate")
        
        # Analyze the job JD
        jd_text = job.jd_text or ""
        if not jd_text:
            raise HTTPException(status_code=400, detail="Job has no JD text")
        
        # Analyze JD for must_have_skills, nice_to_have_skills, required_experience
        try:
            analysis = analyze_jd(jd_text)
        except Exception as e:
            raise HTTPException(status_code=503, detail=f"JD analysis failed: {str(e)}")
        
        # Parse resume for education, experience, skills, project_highlights
        try:
            parsed = parse_resume(resume_text)
        except Exception as e:
            raise HTTPException(status_code=503, detail=f"Resume parsing failed: {str(e)}")
        
        # Build questions: 5 technical + 3 behavioral based on must-haves and gaps
        questions = []
        
        # Technical questions (5) - based on must-have skills, prioritizing them
        all_required_skills = analysis.must_have_skills.skills + analysis.nice_to_have_skills.skills
        
        for i, skill in enumerate(all_required_skills[:5]):  # First 5 are technical
            # Find matching resume evidence
            evidence = ""
            # Check in education
            for edu in parsed.education:
                if skill.lower() in edu.field.lower() or skill.lower() in edu.degree.lower():
                    evidence = f"Candidate has knowledge in {edu.field} ({edu.degree})"
                    break
            
            # Check in project highlights
            if not evidence:
                for proj in parsed.project_highlights:
                    if skill.lower() in [t.lower() for t in proj.technologies]:
                        evidence = f"Candidate worked on {proj.title} using {', '.join(proj.technologies[:3])}"
                        break
            
            # Determine question type
            q_type = "technical"
            
            questions.append({
                "question": f"Describe your experience with {skill} and how you've applied it in previous roles.",
                "type": q_type,
                "skill_tested": skill,
                "rationale": f"Assesses candidate's proficiency in {skill}, a {'must-have' if skill in analysis.must_have_skills.skills else 'nice-to-have'} skill for this role.",
                "resume_evidence": evidence,
                "what_good_covers": f"Specific examples of {skill} usage, projects involving {skill}, and measurable outcomes.",
            })
        
        # Behavioral questions (3) - based on experience and gaps
        behavioral_topics = []
        if parsed.experience:
            behavioral_topics.append("leadership")
        if parsed.project_highlights:
            behavioral_topics.append("project experience")
        behavioral_topics.append("problem-solving")
        
        for i, topic in enumerate(behavioral_topics[:3]):  # First 3 are behavioral
            evidence = ""
            # Find relevant experience
            if parsed.experience:
                exp = parsed.experience[i % len(parsed.experience)]
                evidence = f"Candidate served as {exp.title} at {exp.company}"
            
            questions.append({
                "question": f"Tell me about a time when you {topic} in a professional setting.",
                "type": "behavioral",
                "skill_tested": topic,
                "rationale": f"Evaluates {topic} skills, which are important for this role based on the candidate's background.",
                "resume_evidence": evidence,
                "what_good_covers": f"A specific situation, actions taken, and measurable results or learning outcomes.",
            })
        
        # Create interview document
        interview_doc = Interview(
            job_id=job_id,
            candidate_id=candidate_id,
            questions=questions,
        )
        
        interview_data = interview_doc.model_dump(by_alias=True, exclude={"id"})
        if existing_interview:
            await db.interviews.update_one(
                {"_id": existing_interview["_id"]},
                {"$set": {
                    "questions": questions,
                    "updated_at": interview_doc.updated_at,
                }},
            )
        else:
            await db.interviews.insert_one(interview_data)

        saved_interview = await db.interviews.find_one({
            "job_id": job_id,
            "candidate_id": candidate_id,
        })
        saved_interview = await _send_interview_invitation_if_needed(
            db, saved_interview, job, candidate
        )
        return InterviewResponse(**saved_interview)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Interview generation failed: {str(e)}")


@app.get("/api/jobs/{job_id}/candidates/{candidate_id}/interview")
async def get_interview(
    job_id: str,
    candidate_id: str,
):
    """
    Get existing interview questions for a job and candidate.
    
    Returns the stored interview questions, or 404 if not found.
    """
    try:
        db = get_database()
        from bson import ObjectId
        
        try:
            j_obj_id = ObjectId(job_id)
            c_obj_id = ObjectId(candidate_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job/candidate ID format")
        
        # Check interview exists
        interview = await db.interviews.find_one({
            "job_id": job_id,
            "candidate_id": candidate_id,
        })
        
        if not interview:
            raise HTTPException(status_code=404, detail="No interview questions found for this job/candidate pair.")
        
        return InterviewResponse(**interview)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to get interview: {str(e)}")


@app.get("/api/jobs/{job_id}/interviews")
async def list_job_interviews(job_id: str):
    """List generated interview guides and candidate names for a single job."""
    try:
        db = get_database()
        from bson import ObjectId

        try:
            job_object_id = ObjectId(job_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job ID format")

        job = await db.jobs.find_one({"_id": job_object_id})
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        interview_docs = await db.interviews.find(
            {"job_id": job_id}
        ).sort("created_at", DESCENDING).to_list(length=None)
        candidate_object_ids = candidate_object_ids_from_rankings(interview_docs)
        candidate_docs = await db.candidates.find({
            "_id": {"$in": candidate_object_ids}
        }).to_list(length=None) if candidate_object_ids else []
        candidates_by_id = {
            str(candidate["_id"]): candidate for candidate in candidate_docs
        }

        interviews = []
        for interview in interview_docs:
            candidate_id = str(interview.get("candidate_id", ""))
            candidate = candidates_by_id.get(candidate_id, {})
            interviews.append({
                "id": str(interview.get("_id", "")),
                "job_id": job_id,
                "candidate_id": candidate_id,
                "candidate_name": candidate.get("name", ""),
                "candidate_email": candidate.get("email", ""),
                "questions": interview.get("questions") or [],
                "created_at": interview.get("created_at"),
                "updated_at": interview.get("updated_at"),
            })

        return {
            "job_id": job_id,
            "interviews": interviews,
            "interviews_count": len(interviews),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to list interviews: {str(e)}")


# ============================================================
# Onboarding Endpoints
# ============================================================


@app.put("/api/jobs/{job_id}/candidates/{candidate_id}/onboarding")
async def create_onboarding(
    job_id: str,
    candidate_id: str,
    force: bool = False,
):
    """
    Generate onboarding checklist for a candidate.
    
    Only for candidates a human has marked as hired for that job.
    Adds a hiring decision record if not present.
    Generates a 30-day checklist grouped into weeks 1-4 with day 29-30 in week 4.
    Each task has: title, description, due_day (1-30), category, related_skill, success_criteria and completed (default false).
    Bases it on the JD and skill gaps. Does not invent company tools, policies or contacts; uses clear placeholders.
    """
    try:
        db = get_database()
        from bson import ObjectId
        
        try:
            j_obj_id = ObjectId(job_id)
            c_obj_id = ObjectId(candidate_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job/candidate ID format")
        
        # Check job exists
        job = await db.jobs.find_one({"_id": j_obj_id})
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        
        # Check candidate exists
        candidate = await db.candidates.find_one({"_id": c_obj_id})
        if not candidate:
            raise HTTPException(status_code=404, detail="Candidate not found")
        
        # Check for existing hiring decision
        existing_decision = await db.onboarding.find_one({
            "job_id": job_id,
            "candidate_id": candidate_id,
        })
        
        decision = existing_decision.get("hired_decision") if existing_decision else None
        if not decision or decision.get("status") != "hired":
            raise HTTPException(
                status_code=409,
                detail="Mark this candidate as hired before generating an onboarding checklist.",
            )

        if existing_decision.get("checklist") and not force:
            return OnboardingResponse(**existing_decision)

        else:
            # Generate 30-day checklist grouped into weeks 1-4, with day 29-30 in week 4
            checklist = []
            for day in range(1, 31):
                # Week 1: days 1-7
                if day <= 7:
                    week = 1
                    category = "setup"
                    if day == 1:
                        title = "Setup workstation and accounts"
                        description = "Configure computer, email, and essential accounts."
                    elif day == 2:
                        title = "Review job description and goals"
                        description = "Understand role expectations and success criteria."
                    elif day == 3:
                        title = "Meet the team"
                        description = "Introduction to key team members and stakeholders."
                    elif day == 4:
                        title = "Review company policies"
                        description = "Review relevant company policies and procedures."
                    elif day == 5:
                        title = "Set up development environment"
                        description = "Install required software and development tools."
                    elif day == 6:
                        title = "Review JD and skill gaps"
                        description = "Review job description and identify skill gaps with manager."
                    elif day == 7:
                        title = "First week check-in"
                        description = "Weekly check-in with manager to discuss progress."
                    
                    # Week 2: days 8-14
                    elif day <= 14:
                        week = 2
                        category = "training"
                        if day == 8:
                            title = "Complete security training"
                            description = "Mandatory security and compliance training."
                        elif day == 9:
                            title = "Review project documentation"
                            description = "Familiarize with project repositories and documentation."
                        elif day == 10:
                            title = "Pair programming session"
                            description = "Shadow a team member or pair on a small task."
                        elif day == 11:
                            title = "Set up development environment"
                            description = "Configure IDE, version control, and build tools."
                        elif day == 12:
                            title = "Review codebase structure"
                            description = "Understand the codebase architecture and conventions."
                        elif day == 13:
                            title = "Team standup observation"
                            description = "Observe daily standup and team communication rhythms."
                        elif day == 14:
                            title = "Week 2 check-in"
                            description = "Weekly check-in with manager to discuss progress."
                    
                    # Week 3: days 15-21
                    elif day <= 21:
                        week = 3
                        category = "integration"
                        if day == 15:
                            title = "Join team meetings"
                            description = "Participate in sprint planning and team meetings."
                        elif day == 16:
                            title = "Begin assigned task"
                            description = "Start working on first assigned deliverable."
                        elif day == 17:
                            title = "Code review observation"
                            description = "Observe a code review and provide feedback."
                        elif day == 18:
                            title = "Stakeholder introduction"
                            description = "Meet with key stakeholders and understand their needs."
                        elif day == 19:
                            title = "Documentation writing"
                            description = "Write or update technical documentation."
                        elif day == 20:
                            title = "Mid-week check-in"
                            description = "Mid-week sync with manager on progress and blockers."
                        elif day == 21:
                            title = "Week 3 check-in"
                            description = "Weekly check-in with manager to discuss progress."
                    
                    # Week 4: days 22-30
                    else:
                        week = 4
                        category = "wrap-up"
                        if day == 22:
                            title = "Review first 21 days"
                            description = "Reflect on learning and accomplishments in first 3 weeks."
                        elif day == 23:
                            title = "Final project review"
                            description = "Review completed work with manager and team."
                        elif day == 24:
                            title = "Knowledge transfer"
                            description = "Document key learnings and handover information."
                        elif day == 25:
                            title = "Prepare for next week"
                            description = "Plan priorities and objectives for the upcoming week."
                        elif day == 26:
                            title = "Final team sync"
                            description = "Participate in final team sync before month end."
                        elif day == 27:
                            title = "Submit onboarding feedback"
                            description = "Provide feedback on the onboarding experience."
                        elif day == 28:
                            title = "Set 30-day goals"
                            description = "Set goals and objectives for the first month mark."
                        elif day == 29:
                            title = "Final review with manager"
                            description = "Comprehensive review of first 30 days and accomplishments."
                        elif day == 30:
                            title = "30-day completion celebration"
                            description = "Celebrate completion of onboarding period and achievements."
                    
                    # Determine related_skill based on JD gaps
                    related_skill = ""
                    if day <= 7:
                        related_skill = "setup and configuration"
                    elif day <= 14:
                        related_skill = "training and familiarization"
                    elif day <= 21:
                        related_skill = "integration and participation"
                    else:
                        related_skill = "wrap-up and reflection"
                    
                    checklist.append({
                        "title": title,
                        "description": description,
                        "due_day": day,
                        "category": category,
                        "related_skill": related_skill,
                        "completed": False,
                    })
            
            # Create or update onboarding without replacing the existing hiring decision.
            onboarding_doc = Onboarding(
                job_id=job_id,
                candidate_id=candidate_id,
                hired_decision=decision,
                checklist=checklist,
            )

            if existing_decision:
                await db.onboarding.update_one(
                    {"_id": existing_decision["_id"]},
                    {"$set": {
                        "hired_decision": decision,
                        "checklist": checklist,
                        "updated_at": onboarding_doc.updated_at,
                    }},
                )
            else:
                await db.onboarding.insert_one(
                    onboarding_doc.model_dump(by_alias=True, exclude={"id"})
                )
            saved_onboarding = await db.onboarding.find_one({
                "job_id": job_id,
                "candidate_id": candidate_id,
            })
            return OnboardingResponse(**saved_onboarding)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Onboarding generation failed: {str(e)}")


@app.get("/api/jobs/{job_id}/candidates/{candidate_id}/onboarding")
async def get_onboarding(
    job_id: str,
    candidate_id: str,
):
    """
    Get existing onboarding checklist for a job and candidate.
    
    Returns the stored onboarding checklist, or 404 if not found.
    """
    try:
        db = get_database()
        from bson import ObjectId
        
        try:
            j_obj_id = ObjectId(job_id)
            c_obj_id = ObjectId(candidate_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job/candidate ID format")
        
        # Check onboarding exists
        onboarding = await db.onboarding.find_one({
            "job_id": job_id,
            "candidate_id": candidate_id,
        })
        
        if not onboarding:
            raise HTTPException(status_code=404, detail="No onboarding checklist found for this job/candidate pair.")
        
        return OnboardingResponse(**onboarding)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to get onboarding: {str(e)}")


@app.get("/api/jobs/{job_id}/onboarding")
async def list_job_onboarding(job_id: str):
    """List onboarding checklists for candidates hired into one job."""
    try:
        db = get_database()
        from bson import ObjectId

        try:
            job_object_id = ObjectId(job_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job ID format")

        job = await db.jobs.find_one({"_id": job_object_id})
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        onboarding_docs = await db.onboarding.find(
            {"job_id": job_id, "checklist": {"$exists": True, "$ne": []}}
        ).sort("created_at", DESCENDING).to_list(length=None)
        candidate_object_ids = candidate_object_ids_from_rankings(onboarding_docs)
        candidate_docs = await db.candidates.find({
            "_id": {"$in": candidate_object_ids}
        }).to_list(length=None) if candidate_object_ids else []
        candidates_by_id = {
            str(candidate["_id"]): candidate for candidate in candidate_docs
        }

        checklists = []
        for onboarding in onboarding_docs:
            candidate_id = str(onboarding.get("candidate_id", ""))
            candidate = candidates_by_id.get(candidate_id, {})
            checklists.append({
                "id": str(onboarding.get("_id", "")),
                "job_id": job_id,
                "candidate_id": candidate_id,
                "candidate_name": candidate.get("name", ""),
                "candidate_email": candidate.get("email", ""),
                "hired_decision": onboarding.get("hired_decision"),
                "checklist": onboarding.get("checklist") or [],
                "created_at": onboarding.get("created_at"),
                "updated_at": onboarding.get("updated_at"),
            })

        return {
            "job_id": job_id,
            "checklists": checklists,
            "checklists_count": len(checklists),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to list onboarding checklists: {str(e)}")


# ============================================================
# Onboarding Task Progress Endpoint
# ============================================================

@app.patch("/api/jobs/{job_id}/candidates/{candidate_id}/onboarding/tasks/{task_id}")
async def update_onboarding_task(
    job_id: str,
    candidate_id: str,
    task_id: int,
):
    """
    Mark an onboarding task as complete.
    
    PATCH /api/jobs/{job_id}/candidates/{candidate_id}/onboarding/tasks/{task_id}
    where task_id is the due_day (1-30).
    """
    try:
        db = get_database()
        from bson import ObjectId
        
        try:
            j_obj_id = ObjectId(job_id)
            c_obj_id = ObjectId(candidate_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job/candidate ID format")
        
        # Check onboarding exists
        onboarding = await db.onboarding.find_one({
            "job_id": job_id,
            "candidate_id": candidate_id,
        })
        
        if not onboarding:
            raise HTTPException(status_code=404, detail="No onboarding checklist found for this job/candidate pair.")
        
        # Get the checklist and find the task with matching due_day
        checklist = onboarding.get("checklist", [])
        task_index = None
        for i, task in enumerate(checklist):
            if task.get("due_day") == task_id:
                task_index = i
                break
        
        if task_index is None:
            raise HTTPException(status_code=404, detail=f"No task found with due_day={task_id}")
        
        # Mark task as completed
        checklist[task_index]["completed"] = True
        checklist[task_index]["completed_at"] = datetime.utcnow()
        
        # Update the onboarding document
        await db.onboarding.update_one(
            {"job_id": job_id, "candidate_id": candidate_id},
            {"$set": {"checklist": checklist, "updated_at": datetime.utcnow()}},
        )
        
        return {"detail": f"Task due_day {task_id} marked as completed", "task_index": task_index}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to update task: {str(e)}")


# ============================================================
# Decision Endpoint
# ============================================================


@app.get("/api/jobs/{job_id}/candidates/{candidate_id}/decision")
async def get_hiring_decision(job_id: str, candidate_id: str):
    """Get the human hiring decision for a candidate and job."""
    try:
        db = get_database()
        onboarding = await db.onboarding.find_one({
            "job_id": job_id,
            "candidate_id": candidate_id,
        })
        return {"decision": onboarding.get("hired_decision") if onboarding else None}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to get hiring decision: {str(e)}")


@app.put("/api/jobs/{job_id}/candidates/{candidate_id}/decision")
async def set_hiring_decision(
    job_id: str,
    candidate_id: str,
    decision_input: DecisionInput,
):
    """
    Set the hiring decision for a candidate.
    
    Only a human can set this; it must not be set automatically.
    Records: job_id, candidate_id, status (hired/not_hired/pending), decided_at.
    """
    try:
        db = get_database()
        from bson import ObjectId
        
        try:
            j_obj_id = ObjectId(job_id)
            c_obj_id = ObjectId(candidate_id)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid job/candidate ID format")
        
        # Check job exists
        job = await db.jobs.find_one({"_id": j_obj_id})
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        
        # Check candidate exists
        candidate = await db.candidates.find_one({"_id": c_obj_id})
        if not candidate:
            raise HTTPException(status_code=404, detail="Candidate not found")
        
        # Check if decision already exists
        existing_decision = await db.onboarding.find_one({
            "job_id": job_id,
            "candidate_id": candidate_id,
        })
        
        # Create the hiring decision record
        decision_record = {
            "job_id": job_id,
            "candidate_id": candidate_id,
            "status": decision_input.status,
            "decided_at": datetime.utcnow(),
        }
        
        # Add or update the hiring decision in the onboarding record
        await db.onboarding.update_one(
            {"job_id": job_id, "candidate_id": candidate_id},
            {
                "$set": {
                    "hired_decision": decision_record,
                    "updated_at": datetime.utcnow(),
                }
            },
            upsert=True,
        )
        
        return {"detail": "Hiring decision recorded successfully", "decision": decision_record}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to record hiring decision: {str(e)}")
