import asyncio
import logging
import smtplib
import ssl
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

from app.core.config import settings

logger = logging.getLogger(__name__)
_TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "templates" / "interview_invitation.txt"


def proposed_interview_date(generated_at: datetime | None = None) -> str:
    timezone_info = ZoneInfo(settings.INTERVIEW_TIMEZONE)
    generated_at = generated_at or datetime.now(timezone.utc)
    if generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=timezone.utc)
    local_date = generated_at.astimezone(timezone_info).date()
    return (local_date + timedelta(days=2)).isoformat()


def render_interview_invitation(
    candidate_name: str,
    job_title: str,
    interview_date: str,
) -> tuple[str, str]:
    template = _TEMPLATE_PATH.read_text(encoding="utf-8")
    subject_template, separator, body_template = template.partition("\n\n")
    if not separator or not subject_template.startswith("Subject: "):
        raise ValueError("Interview invitation template must start with a Subject line.")

    values = {
        "candidate_name": candidate_name,
        "job_title": job_title,
        "interview_date": date.fromisoformat(interview_date).strftime("%B %d, %Y"),
    }
    subject = subject_template.removeprefix("Subject: ").format(**values)
    body = body_template.format(**values)
    return subject, body


def _send_email(message: EmailMessage) -> None:
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as server:
        if settings.SMTP_USE_STARTTLS:
            server.starttls(context=ssl.create_default_context())
        if settings.SMTP_USERNAME:
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        server.send_message(message)


async def send_interview_invitation(
    candidate_name: str,
    candidate_email: str,
    job_title: str,
    interview_date: str,
) -> tuple[bool, str | None]:
    if not candidate_email:
        return False, "Candidate email is missing."
    if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL:
        return False, "Email is not configured. Set SMTP_HOST and SMTP_FROM_EMAIL in backend .env."
    if bool(settings.SMTP_USERNAME) != bool(settings.SMTP_PASSWORD):
        return False, "Email is not configured. Set both SMTP_USERNAME and SMTP_PASSWORD."

    subject, body = render_interview_invitation(
        candidate_name or "Candidate",
        job_title or "the selected role",
        interview_date,
    )
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = candidate_email
    message.set_content(body)

    try:
        await asyncio.to_thread(_send_email, message)
    except Exception:
        logger.exception("Could not send interview invitation to %s", candidate_email)
        return False, "SMTP delivery failed; check backend logs and SMTP settings."
    return True, None
