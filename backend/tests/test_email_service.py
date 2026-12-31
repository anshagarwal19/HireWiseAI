import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app.main import _send_interview_invitation_if_needed
from app.services.email_service import (
    proposed_interview_date,
    render_interview_invitation,
    send_interview_invitation,
)


class FakeInterviewCollection:
    def __init__(self, document):
        self.document = document

    async def update_one(self, query, update):
        self.document.update(update["$set"])

    async def find_one(self, query):
        return self.document


class InterviewEmailTests(unittest.IsolatedAsyncioTestCase):
    @patch("app.services.email_service.settings.INTERVIEW_TIMEZONE", "Asia/Kolkata")
    def test_interview_date_is_two_local_calendar_days_after_generation(self):
        generated_at = datetime(2026, 12, 30, 20, 0, tzinfo=timezone.utc)

        self.assertEqual(proposed_interview_date(generated_at), "2027-01-02")

    def test_template_includes_candidate_job_and_proposed_date(self):
        subject, body = render_interview_invitation(
            "Ansh Agarwal",
            "Backend Engineer",
            "2027-01-02",
        )

        self.assertEqual(subject, "Interview invitation for Backend Engineer")
        self.assertIn("Hi Ansh Agarwal,", body)
        self.assertIn("Backend Engineer position", body)
        self.assertIn("January 02, 2027", body)

    @patch("app.services.email_service._send_email")
    @patch("app.services.email_service.settings.SMTP_FROM_EMAIL", "hiring@example.test")
    @patch("app.services.email_service.settings.SMTP_HOST", "smtp.example.test")
    async def test_sends_configured_interview_invitation(self, send_email):
        sent, error = await send_interview_invitation(
            "Ansh Agarwal",
            "ansh@example.test",
            "Backend Engineer",
            "2027-01-02",
        )

        self.assertTrue(sent)
        self.assertIsNone(error)
        send_email.assert_called_once()
        message = send_email.call_args.args[0]
        self.assertEqual(message["To"], "ansh@example.test")
        self.assertIn("Backend Engineer", message.get_content())

    @patch("app.services.email_service.settings.SMTP_FROM_EMAIL", "")
    @patch("app.services.email_service.settings.SMTP_HOST", "")
    async def test_reports_missing_smtp_configuration(self):
        sent, error = await send_interview_invitation(
            "Ansh Agarwal",
            "ansh@example.test",
            "Backend Engineer",
            "2027-01-02",
        )

        self.assertFalse(sent)
        self.assertIn("not configured", error)

    @patch("app.main.proposed_interview_date", return_value="2027-01-02")
    @patch("app.main.send_interview_invitation", return_value=(True, None))
    async def test_interview_generation_sends_and_persists_invitation_status(
        self,
        send_invitation,
        _proposed_date,
    ):
        interview = {
            "job_id": "job-id",
            "candidate_id": "candidate-id",
            "created_at": datetime(2026, 12, 30, tzinfo=timezone.utc),
        }
        db = SimpleNamespace(interviews=FakeInterviewCollection(interview))
        job = SimpleNamespace(title="Backend Engineer")
        candidate = SimpleNamespace(name="Ansh Agarwal", email="ansh@example.test")

        updated = await _send_interview_invitation_if_needed(db, interview, job, candidate)

        self.assertTrue(updated["email_sent"])
        self.assertEqual(updated["proposed_interview_date"], "2027-01-02")
        send_invitation.assert_awaited_once_with(
            candidate_name="Ansh Agarwal",
            candidate_email="ansh@example.test",
            job_title="Backend Engineer",
            interview_date="2027-01-02",
        )

    @patch("app.main.send_interview_invitation")
    async def test_already_sent_invitation_is_not_resent(self, send_invitation):
        interview = {"email_sent": True}
        db = SimpleNamespace(interviews=FakeInterviewCollection(interview))

        updated = await _send_interview_invitation_if_needed(
            db,
            interview,
            SimpleNamespace(title="Backend Engineer"),
            SimpleNamespace(name="Ansh Agarwal", email="ansh@example.test"),
        )

        self.assertIs(updated, interview)
        send_invitation.assert_not_awaited()
