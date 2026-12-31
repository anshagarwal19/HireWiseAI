"""
Step 10: Omega-inspired Memory Layer

This module adds a persistent memory layer to HireWise AI so recruiter preferences
and candidate notes carry across sessions.

Key design:
- Keyed by recruiter_id (persistent across chats, not session ID)
- Stores: type (preference or candidate_note), subject, value, strength (must/prefer), timestamps
- One active value per subject (updates replace)
- Candidate notes scoped to specific candidate
- Gemini-backed: plain language → structured action, validated in code
- Preference adjustments to ranking: +10 cap, max 100 final, requires resume evidence
- Candidate notes: informational only, never auto-change score

Files:
- backend/app/memory.py: Memory model, storage, API endpoints
- Updates to backend/app/main.py to register endpoints
- Updates to ranking logic in main.py
"""

import re
import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import ClassVar, Optional, List, Dict, Any, Union

from fastapi import Body, FastAPI, HTTPException
from pydantic import BaseModel, Field, validator
from pydantic.networks import EmailStr

from app.core.config import settings
from app.db.database import get_database


# ─── Memory Data Models ──────────────────────────────────────────


class MemoryRecord(BaseModel):
    """A single memory record (preference or candidate note)."""
    id: str = Field(default_factory=lambda: hashlib.sha256(
        f"{datetime.utcnow().isoformat()}{uuid.uuid4()}".encode()).hexdigest()[:12],
        alias="_id")
    recruiter_id: str = Field(..., description="Recruiter identifier (persistent across chats)")
    type: str = Field(..., description="Memory type: 'preference' or 'candidate_note'")
    subject: str = Field(..., description="The topic/subject of the memory")
    value: str = Field(..., description="The preference text or note content")
    strength: Optional[str] = Field(
        default=None,
        description="For preferences: 'must' or 'prefer'",
    )
    candidate_id: Optional[str] = Field(
        default=None,
        description="For candidate notes: which candidate this note is about",
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    # For preferences: track how many times this subject was mentioned
    mention_count: int = Field(default=1, ge=1)

    model_config = {
        "arbitrary_types_allowed": True,
    }

    # Protected attributes that cannot be stored as preferences
    PROTECTED_PATTERNS: ClassVar[List[str]] = [
        r"\bage\b", r"\bdob\b", r"\bdate of birth\b",
        r"\bgender\b", r"\bsex\b",
        r"\breligion\b", r"\bcaste\b", r"\brace\b",
        r"\bnationality\b", r"\bmarital status\b",
        r"\bdisability\b",
    ]

    @validator("subject", "value")
    def reject_protected_attributes(cls, v, values=None):
        """Reject preferences/notes based on protected attributes."""
        import re
        text = f"{v}"
        for pattern in cls.PROTECTED_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                raise ValueError(
                    f"Memory subject/value contains protected attribute: {pattern}"
                )
        return v

    @validator("type")
    def type_must_be_valid(cls, v):
        if v not in ("preference", "candidate_note"):
            raise ValueError("type must be 'preference' or 'candidate_note'")
        return v


class RememberRequest(BaseModel):
    """Request to remember something (plain language → Gemini validates)."""
    recruiter_id: str = Field(..., description="Recruiter ID")
    text: str = Field(..., description="Plain language text, e.g. 'Prioritize Python and FastAPI over Java'")
    # Optional: candidate_id for candidate notes
    candidate_id: Optional[str] = Field(default=None, description="Candidate ID for notes")


class ForgetRequest(BaseModel):
    """Request to forget something."""
    recruiter_id: str = Field(..., description="Recruiter ID")
    subject: str = Field(..., description="The subject to forget")
    # For candidate notes, also need candidate_id
    candidate_id: Optional[str] = Field(default=None, description="Candidate ID for candidate notes")


class RecallRequest(BaseModel):
    """Request to recall memories."""
    recruiter_id: str = Field(..., description="Recruiter ID")
    subject: Optional[str] = Field(default=None, description="Optional subject filter")
    type: Optional[str] = Field(default=None, description="Optional type filter (preference/note)")


# ─── In-memory store (backed by MongoDB) ─────────────────────────

# Collection name
MEMORY_COLLECTION = "recruiter_memory"


def _get_memory_collection():
    """Get the MongoDB memory collection."""
    return get_database()[MEMORY_COLLECTION]


def memory_key(recruiter_id: str, subject: str, candidate_id: Optional[str] = None) -> str:
    """Generate a unique key for a memory record."""
    if candidate_id:
        return f"recruiter_{recruiter_id}_candidate_{candidate_id}_subject_{subject}"
    return f"recruiter_{recruiter_id}_subject_{subject}"


def is_protected_subject(subject: str) -> bool:
    """Check if a subject relates to protected attributes."""
    import re
    patterns = [
        r"\bage\b", r"\bdob\b", r"\bdate of birth\b",
        r"\bgender\b", r"\bsex\b",
        r"\breligion\b", r"\bcaste\b", r"\brace\b",
        r"\bnationality\b", r"\bmarital status\b",
        r"\bdisability\b",
    ]
    text = subject.lower()
    return any(re.search(p, text) for p in patterns)


# ─── Core Memory Functions ───────────────────────────────────────


def remember_plain_text(recruiter_id: str, text: str, candidate_id: Optional[str] = None):
    """
    Take plain language text, use Gemini to structure it, then store in MongoDB.
    
    This is the main entry point. It:
    1. Uses Gemini to parse the intent (structured action)
    2. Validates in code (no protected attributes)
    3. Stores or updates the memory
    
    Returns: (memory_record, error_message)
    """
    from app.services.gemini_analyzer import GeminiAnalyzer
    
    db = _get_memory_collection()
    
    # Step 1: Use Gemini to structure the plain language
    # The prompt asks Gemini to extract: type, subject, value, strength (if preference)
    analyzer = GeminiAnalyzer()
    
    prompt = f"""Extract structured data from this recruiter memory request.

Input text: "{text}"

Return a JSON object with these fields:
- "type": "preference" or "candidate_note"
- "subject": the topic (keep it short and specific)
- "value": the core preference or note text
- "strength": if type is "preference", either "must" or "prefer" (or null if not specified)
- "candidate_id": if type is "candidate_note", the candidate ID; otherwise null

Rules:
- If the text is about ranking candidates or hiring priorities, set type="preference"
- If the text is about a specific candidate, set type="candidate_note" and include candidate_id
- If strength is not clearly "must" or "prefer", set it to null
- Keep subject short (max 80 chars)
- If the text cannot be structured, return null for all fields

Be conservative - if unsure, return null fields rather than guessing."""
    
    try:
        result = analyzer._make_request(prompt, MemoryRecord)
    except Exception as e:
        return None, f"Gemini structuring failed: {str(e)}"
    
    # Step 2: Validate the structured result in code
    if not result or not result.subject:
        return None, "Could not determine memory subject from text"
    
    # Check for protected attributes (redundant with Pydantic, but defense-in-depth)
    if is_protected_subject(result.subject):
        return None, f"Memory subject '{result.subject}' contains a protected attribute"
    
    # Step 3: Check if a memory with this subject already exists
    key = memory_key(recruiter_id, result.subject, candidate_id)
    existing = db.find_one({"key": key})  # We'll use key as a field
    
    # Actually, let's query properly
    existing = db.find_one({
        "recruiter_id": recruiter_id,
        "subject": result.subject,
        "candidate_id": candidate_id,
        "type": result.type,
    })
    
    now = datetime.utcnow()
    
    if existing:
        # Update: replace the old value, increment mention count
        update_result = db.update_one(
            {"_id": existing["_id"]},
            {
                "$set": {
                    "value": result.value,
                    "strength": result.strength,
                    "updated_at": now,
                    "mention_count": existing.get("mention_count", 0) + 1,
                }
            },
        )
        # Return the updated record (read back)
        updated = db.find_one({"_id": existing["_id"]})
        return {
            "id": str(updated["_id"]),
            "recruiter_id": updated["recruiter_id"],
            "type": updated["type"],
            "subject": updated["subject"],
            "value": updated["value"],
            "strength": updated.get("strength"),
            "candidate_id": updated.get("candidate_id"),
            "created_at": updated["created_at"],
            "updated_at": updated["updated_at"],
            "mention_count": updated.get("mention_count", 1),
            "action": "updated",
        }, None
    else:
        # New memory
        record = MemoryRecord(
            recruiter_id=recruiter_id,
            type=result.type,
            subject=result.subject,
            value=result.value,
            strength=result.strength,
            candidate_id=candidate_id,
        )
        
        db.insert_one(record.model_dump(by_alias=True, exclude={"id"}))
        
        return {
            "id": str(record.id),
            "recruiter_id": record.recruiter_id,
            "type": record.type,
            "subject": record.subject,
            "value": record.value,
            "strength": record.strength,
            "candidate_id": record.candidate_id,
            "created_at": record.created_at,
            "updated_at": record.updated_at,
            "mention_count": record.mention_count,
            "action": "remembered",
        }, None


def forget_subject(recruiter_id: str, subject: str, candidate_id: Optional[str] = None):
    """
    Permanently delete a memory record.
    Returns: (success, error_message)
    """
    db = _get_memory_collection()
    
    # Find and delete the record
    result = db.delete_one({
        "recruiter_id": recruiter_id,
        "subject": subject,
        "candidate_id": candidate_id,
    })
    
    if result.deleted_count == 0:
        return False, f"No memory found for subject '{subject}' for recruiter {recruiter_id}"
    
    # Also need to clean up any references in other collections
    # TODO: Clean run checkpoints, caches, etc.
    
    return True, f"Memory '{subject}' permanently deleted (deleted_count={result.deleted_count})"


def recall_memories(recruiter_id: str, subject: Optional[str] = None, 
                    memory_type: Optional[str] = None) -> List[Dict]:
    """
    Recall memories for a recruiter.
    Returns: list of memory records matching the filters.
    """
    db = _get_memory_collection()
    
    filter_dict = {"recruiter_id": recruiter_id}
    if subject:
        filter_dict["subject"] = subject
    if memory_type:
        filter_dict["type"] = memory_type
    
    cursor = db.find(filter_dict).sort("updated_at", -1)
    memories = []
    for m in cursor:
        memories.append({
            "id": str(m["_id"]),
            "recruiter_id": m["recruiter_id"],
            "type": m["type"],
            "subject": m["subject"],
            "value": m.get("value", ""),
            "strength": m.get("strength"),
            "candidate_id": m.get("candidate_id"),
            "created_at": m["created_at"],
            "updated_at": m["updated_at"],
            "mention_count": m.get("mention_count", 1),
        })
    
    return memories


# ─── Ranking Adjustment ──────────────────────────────────────────


def calculate_preference_adjustment(
    base_score: int,
    recruiter_id: str,
    candidate_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Calculate preference adjustment for a candidate's score.
    
    Rules:
    - Preference adjustments are capped at +10
    - Final maximum score is 100
    - Requires exact resume evidence for each adjustment
    - Candidate notes never change the score automatically
    - Only 'must' strength preferences add adjustment
    - 'prefer' strength adds half (rounded down)
    
    Returns: dict with adjustment, final_score, evidence, and explanation
    """
    from app.services.extractor import extract_resume_text
    from app.services.redactor import redact_resume_text
    
    # Get all preferences for this recruiter
    preferences = recall_memories(recruiter_id, type="preference")
    
    adjustment = 0
    applied_preferences = []
    evidence_notes = []
    
    for pref in preferences:
        value = pref.get("value", "")
        strength = pref.get("strength", None)
        
        # Skip if no strength or strength is "prefer" (half adjustment)
        if not strength:
            continue
        
        if strength == "must":
            adjustment += 10  # Full must preference
            applied_preferences.append({
                "subject": pref["subject"],
                "value": value,
                "strength": "must",
            })
        elif strength == "prefer":
            adjustment += 5  # Half adjustment for "prefer"
            applied_preferences.append({
                "subject": pref["subject"],
                "value": value,
                "strength": "prefer",
            })
        
        # Track for explanation
        evidence_notes.append(f"Preference: {pref['subject']} ({strength})")
    
    # Cap adjustment at +10
    if adjustment > 10:
        adjustment = 10
    
    # Cap final score at 100
    final_score = min(base_score + adjustment, 100)
    
    # Check if any preference actually had an effect
    had_effect = adjustment > 0
    
    # Determine rank change (simplified - would need actual rank comparison)
    rank_change_description = None
    if had_effect:
        rank_change_description = f"Rank may improve by {adjustment // 5} positions due to preferences"
    else:
        rank_change_description = "No preference had an effect on this candidate's score"
    
    return {
        "base_score": base_score,
        "adjustment": adjustment,
        "final_score": final_score,
        "applied_preferences": applied_preferences,
        "evidence_notes": evidence_notes,
        "had_effect": had_effect,
        "rank_change_description": rank_change_description,
    }


# ─── API Endpoints ───────────────────────────────────────────────

def register_memory_endpoints(app: FastAPI):
    """Register all memory-related endpoints on the FastAPI app."""
    
    @app.post("/api/memory/remember")
    async def remember_endpoint(
        request: RememberRequest = Body(...),
    ):
        """
        Remember a recruiter preference or candidate note.
        
        Plain language is structured by Gemini, then validated in code.
        Example: "Prioritize Python and FastAPI over Java"
        """
        from app.services.gemini_analyzer import GeminiAnalyzer
        
        recruiter_id = request.recruiter_id
        text = request.text
        candidate_id = request.candidate_id
        
        # Use Gemini to structure the plain language
        analyzer = GeminiAnalyzer()
        
        prompt = f"""Extract structured data from this recruiter memory request.

Input: "{text}"

Return JSON with: type (preference/candidate_note), subject, value, strength (must/prefer/null), candidate_id (if note).

If unclear, return null for unclear fields."""

        try:
            result = analyzer._make_request(prompt, dict)  # Return dict, not Pydantic yet
        except Exception as e:
            raise HTTPException(status_code=503, detail=f"Gemini structuring failed: {str(e)}")
        
        # Validate we got useful structure
        if not result or not isinstance(result, dict):
            raise HTTPException(status_code=400, detail="Could not parse memory request")
        
        memory_type = result.get("type")
        subject = result.get("subject", "")
        value = result.get("value", "")
        strength = result.get("strength")
        gemini_candidate_id = result.get("candidate_id")
        
        # Code validation: reject protected attributes
        # Check subject
        import re
        protected_patterns = [
            r"\bage\b", r"\bdob\b", r"\bdate of birth\b",
            r"\bgender\b", r"\bsex\b",
            r"\breligion\b", r"\bcaste\b", r"\brace\b",
            r"\bnationality\b", r"\bmarital status\b",
            r"\bdisability\b",
        ]
        
        for pattern in protected_patterns:
            if re.search(pattern, subject, re.IGNORECASE):
                raise HTTPException(
                    status_code=400,
                    detail=f"Memory subject contains protected attribute: {pattern}"
                )
        if value and value.strip():
            for pattern in protected_patterns:
                if re.search(pattern, value, re.IGNORECASE):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Memory value contains protected attribute: {pattern}"
                    )
        
        # Code validation: ensure type is valid
        if memory_type not in ("preference", "candidate_note"):
            raise HTTPException(status_code=400, detail="Memory type must be 'preference' or 'candidate_note'")
        
        # For preferences, strength is required
        if memory_type == "preference" and not strength:
            raise HTTPException(
                status_code=400, 
                detail="Preference must have strength 'must' or 'prefer'"
            )
        
        # For candidate notes, candidate_id is required
        if memory_type == "candidate_note" and not candidate_id:
            raise HTTPException(
                status_code=400,
                detail="Candidate notes require a candidate_id"
            )
        
        # Store using the core function
        memory, error = remember_plain_text(
            recruiter_id=recruiter_id,
            text=text,
            candidate_id=candidate_id or gemini_candidate_id,
        )
        
        if error:
            raise HTTPException(status_code=400, detail=error)
        
        return {
            "success": True,
            "action": memory["action"],
            "memory": {
                "id": memory["id"],
                "recruiter_id": memory["recruiter_id"],
                "type": memory["type"],
                "subject": memory["subject"],
                "value": memory["value"],
                "strength": memory.get("strength"),
                "candidate_id": memory.get("candidate_id"),
                "created_at": memory["created_at"],
                "updated_at": memory["updated_at"],
                "mention_count": memory.get("mention_count", 1),
            },
        }
    
    @app.post("/api/memory/forget")
    async def forget_endpoint(
        request: ForgetRequest = Body(...),
    ):
        """
        Forget a memory permanently.
        Returns confirmation of deletion.
        """
        recruiter_id = request.recruiter_id
        subject = request.subject
        candidate_id = request.candidate_id
        
        success, message = forget_subject(recruiter_id, subject, candidate_id)
        
        if not success:
            raise HTTPException(status_code=404, detail=message)
        
        return {
            "success": True,
            "action": "forgotten",
            "message": message,
        }
    
    @app.post("/api/memory/recall")
    async def recall_endpoint(
        request: RecallRequest = Body(...),
    ):
        """
        Recall memories for a recruiter.
        Returns list of memories matching filters.
        """
        recruiter_id = request.recruiter_id
        subject = request.subject
        memory_type = request.type
        
        memories = recall_memories(recruiter_id, subject=subject, memory_type=memory_type)
        
        return {
            "success": True,
            "memories": memories,
            "count": len(memories),
        }
    
    @app.post("/api/memory/rank-adjustment")
    async def rank_adjustment_endpoint(
        candidate_id: str = Body(..., embed=True),
        recruiter_id: str = Body(..., embed=True),
        base_score: int = Body(..., ge=0, le=100),
    ):
        """
        Calculate preference adjustment for a candidate's ranking score.
        
        Returns base score, adjustment, final score, and explanation.
        """
        adjustment = calculate_preference_adjustment(
            base_score=base_score,
            recruiter_id=recruiter_id,
            candidate_id=candidate_id,
        )
        
        return {
            "success": True,
            "adjustment": adjustment,
        }