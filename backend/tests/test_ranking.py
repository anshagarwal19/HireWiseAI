import unittest
from datetime import datetime

from app.services.ranking import (
    build_ranking_results,
    candidate_object_ids_from_rankings,
    filter_evaluations_for_eligible_candidates,
    filter_evaluations_for_existing_candidates,
    rank_evaluations,
)


class RankingTests(unittest.TestCase):
    def test_ranks_all_candidates_by_score_and_explains_ties(self):
        evaluations = [
            {
                "candidate_id": "000000000000000000000003",
                "match_score": 64,
                "evaluated_at": datetime(2026, 1, 3),
                "must_have_score": 40,
                "nice_to_have_score": 10,
                "experience_score": 14,
                "must_have_evidence": ["Python: \"Python project\""],
                "nice_to_have_evidence": [],
                "not_found_skills": ["Docker"],
                "experience_evidence": "Required 2+ years; estimated 2 years.",
            },
            {
                "candidate_id": "000000000000000000000001",
                "match_score": 88,
                "evaluated_at": datetime(2026, 1, 1),
                "must_have_score": 65,
                "nice_to_have_score": 12,
                "experience_score": 11,
                "must_have_evidence": ["Python: \"Python role\""],
                "nice_to_have_evidence": ["Docker: \"Docker project\""],
                "not_found_skills": [],
                "experience_evidence": "Required 2+ years; estimated 2 years.",
            },
            {
                "candidate_id": "000000000000000000000002",
                "match_score": 88,
                "evaluated_at": datetime(2026, 1, 2),
                "must_have_score": 63,
                "nice_to_have_score": 14,
                "experience_score": 11,
                "must_have_evidence": [],
                "nice_to_have_evidence": [],
                "not_found_skills": ["Python"],
                "experience_evidence": "Required 2+ years; estimated 2 years.",
            },
        ]

        ranked = rank_evaluations(evaluations)
        results = build_ranking_results(
            ranked,
            {
                "000000000000000000000001": {
                    "name": "First Candidate",
                    "email": "first@example.test",
                }
            },
        )

        self.assertEqual(
            [(row["candidate_id"], row["rank"]) for row in results],
            [
                ("000000000000000000000001", 1),
                ("000000000000000000000002", 1),
                ("000000000000000000000003", 3),
            ],
        )
        self.assertEqual(results[0]["candidate_name"], "First Candidate")
        self.assertIn("Must-have skills contributed", results[0]["explanation"])
        self.assertIn("Tied with rank #1", results[1]["comparison_with_above"])
        self.assertIn("24 points lower", results[2]["comparison_with_above"])
        self.assertEqual(len(results), 3)

    def test_candidate_object_id_lookup_deduplicates_ids(self):
        rankings = [
            {"candidate_id": "000000000000000000000001"},
            {"candidate_id": "000000000000000000000001"},
            {"candidate_id": "invalid-id"},
        ]

        object_ids = candidate_object_ids_from_rankings(rankings)

        self.assertEqual([str(object_id) for object_id in object_ids], [
            "000000000000000000000001"
        ])

    def test_filters_evaluations_for_deleted_candidates(self):
        evaluations = [
            {"candidate_id": "000000000000000000000001", "match_score": 80},
            {"candidate_id": "000000000000000000000002", "match_score": 60},
        ]

        visible = filter_evaluations_for_existing_candidates(
            evaluations,
            {"000000000000000000000001": {"name": "Still Here"}},
        )

        self.assertEqual(
            [evaluation["candidate_id"] for evaluation in visible],
            ["000000000000000000000001"],
        )

    def test_filters_evaluations_for_blocked_resume_reviews(self):
        evaluations = [
            {"candidate_id": "000000000000000000000001", "match_score": 80},
            {"candidate_id": "000000000000000000000002", "match_score": 60},
        ]

        visible = filter_evaluations_for_eligible_candidates(
            evaluations,
            {
                "000000000000000000000001": {
                    "resume_review": [{"blocks_evaluation": True}],
                },
                "000000000000000000000002": {
                    "resume_review": [{"blocks_evaluation": False}],
                },
            },
        )

        self.assertEqual(
            [evaluation["candidate_id"] for evaluation in visible],
            ["000000000000000000000002"],
        )


if __name__ == "__main__":
    unittest.main()
