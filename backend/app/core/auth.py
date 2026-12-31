import asyncio
from contextvars import ContextVar, Token
from functools import lru_cache
from typing import Optional

import jwt
from fastapi import HTTPException, Request
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError, PyJWTError
from jwt import PyJWKClient
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.config import settings


current_owner_id: ContextVar[Optional[str]] = ContextVar("current_owner_id", default=None)


@lru_cache(maxsize=4)
def _jwks_client(supabase_url: str) -> PyJWKClient:
    return PyJWKClient(
        f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json",
        cache_keys=True,
        timeout=5,
    )


def _decode_access_token(token: str) -> str:
    supabase_url = settings.SUPABASE_URL.rstrip("/")
    if not supabase_url:
        raise RuntimeError("SUPABASE_URL is not configured")

    issuer = f"{supabase_url}/auth/v1"
    header = jwt.get_unverified_header(token)
    algorithm = header.get("alg")

    if algorithm == "HS256" and settings.SUPABASE_JWT_SECRET:
        key = settings.SUPABASE_JWT_SECRET
        algorithms = ["HS256"]
    elif algorithm in {"ES256", "RS256"}:
        key = _jwks_client(supabase_url).get_signing_key_from_jwt(token).key
        algorithms = [algorithm]
    else:
        raise jwt.InvalidAlgorithmError("Unsupported access token algorithm")

    claims = jwt.decode(
        token,
        key,
        algorithms=algorithms,
        audience="authenticated",
        issuer=issuer,
        options={"require": ["exp", "sub", "aud", "iss"]},
    )
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise jwt.InvalidTokenError("Missing authenticated user")
    return subject


async def require_supabase_user(request: Request) -> Optional[str]:
    if request.url.path in {"/", "/api/health", "/favicon.ico"}:
        return None

    if not request.url.path.startswith("/api/"):
        return None

    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.casefold() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Authentication required.")

    if not settings.SUPABASE_URL:
        raise HTTPException(status_code=503, detail="Supabase authentication is not configured.")

    try:
        return await asyncio.to_thread(_decode_access_token, token.strip())
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="Supabase authentication is not configured.",
        ) from exc
    except PyJWKClientConnectionError as exc:
        raise HTTPException(
            status_code=503,
            detail="Unable to verify access token with Supabase right now.",
        ) from exc
    except (PyJWKClientError, PyJWTError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token.") from exc


class SupabaseAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        try:
            owner_id = await require_supabase_user(request)
        except HTTPException as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
                headers=exc.headers,
            )

        owner_token: Optional[Token] = None
        if owner_id is not None:
            owner_token = current_owner_id.set(owner_id)
        try:
            return await call_next(request)
        finally:
            if owner_token is not None:
                current_owner_id.reset(owner_token)
