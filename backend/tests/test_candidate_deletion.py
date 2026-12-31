import unittest
from types import SimpleNamespace
from unittest.mock import patch

from bson import ObjectId

from app.main import delete_candidate


class FakeCollection:
    def __init__(self, *, document=None, deleted_count=0):
        self.document = document
        self.deleted_count = deleted_count
        self.delete_queries = []

    async def find_one(self, query):
        return self.document

    async def delete_many(self, query):
        self.delete_queries.append(query)
        return SimpleNamespace(deleted_count=self.deleted_count)

    async def delete_one(self, query):
        return SimpleNamespace(deleted_count=self.deleted_count)


class CandidateDeletionTests(unittest.IsolatedAsyncioTestCase):
    async def test_delete_candidate_cascades_and_reports_related_record_counts(self):
        candidate_id = "6b35031a915188dab907f3b1"
        candidate_object_id = ObjectId(candidate_id)
        db = SimpleNamespace(
            candidates=FakeCollection(document={"_id": candidate_object_id}, deleted_count=1),
            evaluations=FakeCollection(deleted_count=2),
            interviews=FakeCollection(deleted_count=1),
            onboarding=FakeCollection(deleted_count=3),
        )

        with patch("app.main.get_database", return_value=db):
            result = await delete_candidate(candidate_id)

        expected_reference = {
            "candidate_id": {"$in": [candidate_id, candidate_object_id]}
        }
        self.assertEqual(result["deleted_count"], 1)
        self.assertEqual(result["deleted_evaluations"], 2)
        self.assertEqual(result["deleted_interviews"], 1)
        self.assertEqual(result["deleted_onboarding"], 3)
        self.assertEqual(db.evaluations.delete_queries, [expected_reference])
        self.assertEqual(db.interviews.delete_queries, [expected_reference])
        self.assertEqual(db.onboarding.delete_queries, [expected_reference])


if __name__ == "__main__":
    unittest.main()
