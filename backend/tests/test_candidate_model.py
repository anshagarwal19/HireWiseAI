import unittest

from bson import ObjectId

from app.models.candidates import Candidate, CandidateResponse, ResumeReviewFinding


class CandidateModelTests(unittest.TestCase):
    def test_candidate_accepts_mongo_object_id(self):
        candidate_id = ObjectId("6b35031a915188dab907f3b1")

        candidate = Candidate(
            _id=candidate_id,
            name="Test Candidate",
            email="test@example.com",
        )

        self.assertEqual(candidate.id, str(candidate_id))

    def test_resume_review_findings_are_returned_with_candidate(self):
        response = CandidateResponse(
            name="Test Candidate",
            email="test@example.com",
            education=[],
            experience=[],
            skills=[],
            project_highlights=[],
            resume_review=[
                ResumeReviewFinding(
                    issue="Metric exceeds 100%.",
                    evidence="Accuracy: 120%",
                )
            ],
        )

        payload = response.model_dump()

        self.assertEqual(payload["resume_review"][0]["issue"], "Metric exceeds 100%.")
        self.assertEqual(payload["resume_review"][0]["evidence"], "Accuracy: 120%")


if __name__ == "__main__":
    unittest.main()
