import asyncio
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from bson import ObjectId
from docx import Document
from fastapi import HTTPException, UploadFile

from app.main import evaluate_job, upload_candidate_resume
from app.services.gemini_analyzer import EducationEntry, ResumeParse


class FakeCandidateCollection:
    def __init__(self, document=None):
        self.document = document
        self.insert_count = 0

    async def find_one(self, query):
        if "email" in query:
            return None
        return self.document

    async def insert_one(self, document):
        self.insert_count += 1
        self.document = {**document, "_id": ObjectId()}
        return SimpleNamespace(inserted_id=self.document["_id"])

    async def update_one(self, query, update):
        self.document.update(update["$set"])
        return SimpleNamespace(modified_count=1)

    async def delete_one(self, query):
        self.document = None
        return SimpleNamespace(deleted_count=1)


class FakeRelatedCollection:
    def __init__(self):
        self.delete_count = 0

    async def delete_many(self, query):
        self.delete_count += 1
        return SimpleNamespace(deleted_count=1)


class ResumeUploadReviewTests(unittest.TestCase):
    def test_upload_redacts_protected_attributes_and_returns_review_findings(self):
        document = Document()
        document.add_paragraph("Caste: OBC")
        document.add_paragraph("Experiance with Python services")
        content = io.BytesIO()
        document.save(content)
        content.seek(0)
        upload = UploadFile(filename="candidate.docx", file=content)
        candidates = FakeCandidateCollection()

        def fake_parse(text):
            self.assertNotIn("OBC", text)
            return ResumeParse(
                education=[],
                experience=[],
            )

        with patch("app.main.get_database", return_value=SimpleNamespace(candidates=candidates)), patch(
            "app.main.parse_resume", side_effect=fake_parse
        ):
            result = asyncio.run(
                upload_candidate_resume(
                    file=upload,
                    name="Test Candidate",
                    email="candidate@example.com",
                )
            )

        issues = {finding.issue for finding in result.resume_review}
        self.assertIn("Possible spelling error; please verify.", issues)
        self.assertFalse(any(finding.blocks_evaluation for finding in result.resume_review))
        self.assertNotIn("OBC", result.resume_text)
        self.assertNotIn("OBC", candidates.document["resume_text"])

    def test_blocking_upload_is_rejected_without_database_insert(self):
        document = Document()
        document.add_paragraph("CGPA: 11.4/10")
        content = io.BytesIO()
        document.save(content)
        content.seek(0)
        upload = UploadFile(filename="blocked.docx", file=content)
        candidates = FakeCandidateCollection()

        with patch("app.main.get_database", return_value=SimpleNamespace(candidates=candidates)), patch(
            "app.main.parse_resume",
            return_value=ResumeParse(education=[], experience=[]),
        ):
            with self.assertRaises(HTTPException) as context:
                asyncio.run(
                    upload_candidate_resume(
                        file=upload,
                        name="Blocked Candidate",
                        email="blocked@example.com",
                    )
                )

        self.assertEqual(context.exception.status_code, 422)
        self.assertEqual(candidates.insert_count, 0)
        self.assertIsNone(candidates.document)

    def test_upload_rejects_source_verified_overlapping_degrees_without_persisting(self):
        document = Document()
        for line in [
            "Education",
            "B.Tech, ABC University, Delhi",
            "2023-2026",
            "Full-time",
            "MBA, XYZ Institute, Mumbai",
            "2023-2026",
            "Full-time",
        ]:
            document.add_paragraph(line)
        content = io.BytesIO()
        document.save(content)
        content.seek(0)
        upload = UploadFile(filename="overlapping-degrees.docx", file=content)
        candidates = FakeCandidateCollection()

        parsed = ResumeParse(
            education=[
                EducationEntry(
                    degree="B.Tech",
                    institution="ABC University",
                    start_year=2023,
                    end_year=2026,
                    location="Delhi",
                    full_time=True,
                    source_quote="B.Tech, ABC University, Delhi 2023-2026 Full-time",
                ),
                EducationEntry(
                    degree="MBA",
                    institution="XYZ Institute",
                    start_year=2023,
                    end_year=2026,
                    location="Mumbai",
                    full_time=True,
                    source_quote="MBA, XYZ Institute, Mumbai 2023-2026 Full-time",
                ),
            ],
            experience=[],
        )

        with patch("app.main.get_database", return_value=SimpleNamespace(candidates=candidates)), patch(
            "app.main.parse_resume",
            return_value=parsed,
        ):
            with self.assertRaises(HTTPException) as context:
                asyncio.run(
                    upload_candidate_resume(
                        file=upload,
                        name="Rohan Mehta",
                        email="rohan@example.com",
                    )
                )

        self.assertEqual(context.exception.status_code, 422)
        self.assertEqual(candidates.insert_count, 0)
        self.assertIsNone(candidates.document)
        self.assertIn(
            "Overlapping full-time degrees are listed in different cities.",
            str(context.exception.detail),
        )

    def test_existing_candidate_can_be_reaudited(self):
        from app.main import review_existing_candidate_resume

        candidate_id = ObjectId()
        candidates = FakeCandidateCollection(
            {
                "_id": candidate_id,
                "name": "Existing Candidate",
                "email": "existing@example.com",
                "resume_text": "Built Python services. Accuracy: 120%",
                "education": [],
                "experience": [],
                "skills": [],
                "project_highlights": [],
            }
        )

        with patch("app.main.get_database", return_value=SimpleNamespace(candidates=candidates)):
            result = asyncio.run(review_existing_candidate_resume(str(candidate_id)))

        self.assertIn(
            "A percentage or performance metric exceeds 100%.",
            {finding.issue for finding in result.resume_review},
        )
        self.assertEqual(
            result.model_dump()["resume_review"],
            candidates.document["resume_review"],
        )

    def test_evaluation_endpoint_rejects_a_blocked_resume_before_scoring(self):
        candidate_id = ObjectId()
        job_id = ObjectId()
        candidate_collection = FakeCandidateCollection(
            {
                "_id": candidate_id,
                "name": "Bad Resume",
                "email": "bad@example.com",
                "resume_text": "CGPA: 11.4/10",
                "education": ["BTech"],
                "experience": ["Engineer, 2023-2025"],
                "skills": [],
                "project_highlights": [],
            }
        )

        class FakeJobs:
            async def find_one(self, query):
                return {"_id": job_id, "title": "Engineer", "jd_text": "Python"}

        class FakeEvaluations(FakeRelatedCollection):
            def __init__(self):
                super().__init__()

            async def find_one(self, query):
                raise AssertionError("A blocked candidate must not be evaluated")

        evaluations = FakeEvaluations()
        interviews = FakeRelatedCollection()
        onboarding = FakeRelatedCollection()
        db = SimpleNamespace(
            jobs=FakeJobs(),
            candidates=candidate_collection,
            evaluations=evaluations,
            interviews=interviews,
            onboarding=onboarding,
        )
        with patch("app.main.get_database", return_value=db), patch(
            "app.main.evaluate_candidate",
            side_effect=AssertionError("A blocked candidate must not be scored"),
        ):
            with self.assertRaises(HTTPException) as context:
                asyncio.run(evaluate_job(str(job_id), [str(candidate_id)]))

        self.assertEqual(context.exception.status_code, 422)
        self.assertIsNone(candidate_collection.document)
        self.assertEqual(evaluations.delete_count, 1)
        self.assertEqual(interviews.delete_count, 1)
        self.assertEqual(onboarding.delete_count, 1)


if __name__ == "__main__":
    unittest.main()
