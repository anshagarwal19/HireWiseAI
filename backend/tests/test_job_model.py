import unittest

from bson import ObjectId

from app.models.candidates import Candidate
from app.models.jobs import Job
from app.services.gemini_analyzer import ResumeParse
from app.services.matcher import evaluate_candidate


class JobModelTests(unittest.TestCase):
    def test_job_accepts_mongo_object_id_and_matcher_scores_candidate(self):
        job_id = ObjectId("6b34f0be3dc952f76d494b9b")
        candidate_id = ObjectId("6b35031a915188dab907f3b1")
        job = Job(
            _id=job_id,
            title="Junior Python Developer",
            jd_text="Build Python services and use Docker.",
            must_have_skills=["Python"],
            nice_to_have_skills=["Docker"],
            required_experience_minimum_years=0,
        )
        candidate = Candidate(
            _id=candidate_id,
            name="Test Candidate",
            email="test@example.com",
            skills=["Python", "Docker"],
            resume_text="Built Python services with Docker.",
        )

        result = evaluate_candidate(job, candidate)

        self.assertEqual(job.id, str(job_id))
        self.assertGreater(result["match_score"], 0)
        self.assertEqual(result["score_breakdown"]["must_have_score"], 70)
        self.assertEqual(result["score_breakdown"]["nice_to_have_score"], 15)

    def test_null_resume_parse_fields_do_not_zero_match_scores(self):
        parsed = ResumeParse.model_validate({
            "education": [{"degree": None, "field": None, "institution": None}],
            "experience": [{"title": None, "company": None, "duration": None, "description": None}],
            "skills": {"technical": None, "soft": None, "tools": None},
            "project_highlights": [],
        })
        job = Job(
            title="Python Engineer",
            jd_text="Build Python services and use Docker.",
            must_have_skills=["Python"],
            nice_to_have_skills=["Docker"],
            required_experience_minimum_years=0,
        )
        candidate = Candidate(
            name="Parsed Candidate",
            email="parsed@example.test",
            resume_text="Built Python services with Docker.",
            education=[],
            experience=[],
            skills=parsed.skills.technical + parsed.skills.soft + parsed.skills.tools,
        )

        result = evaluate_candidate(job, candidate)

        self.assertEqual(result["match_score"], 100)
        self.assertEqual(result["score_breakdown"]["must_have_score"], 70)
        self.assertEqual(result["score_breakdown"]["nice_to_have_score"], 15)

    def test_unstructured_year_range_cannot_be_scored_as_work_experience(self):
        job = Job(
            title="Experienced Engineer",
            jd_text="Requires five years of experience.",
            required_experience_minimum_years=5,
        )
        candidate = Candidate(
            name="Date Only Candidate",
            email="date-only@example.test",
            resume_text="1990-2020",
            experience=[],
        )

        result = evaluate_candidate(job, candidate)

        self.assertEqual(result["score_breakdown"]["experience_score"], 0)
        self.assertTrue(result["provisional"])
        self.assertIn("missing_dates", result["date_flags"])

    def test_structured_employment_range_still_scores_experience(self):
        job = Job(
            title="Experienced Engineer",
            jd_text="Requires five years of experience.",
            required_experience_minimum_years=5,
        )
        candidate = Candidate(
            name="Experienced Candidate",
            email="experienced@example.test",
            experience=["Software Engineer at Example Co, 2019-2023"],
        )

        result = evaluate_candidate(job, candidate)

        self.assertEqual(result["score_breakdown"]["experience_score"], 12)
        self.assertFalse(result["provisional"])


if __name__ == "__main__":
    unittest.main()
