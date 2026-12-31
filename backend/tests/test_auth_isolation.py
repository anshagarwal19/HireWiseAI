import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth import SupabaseAuthMiddleware, current_owner_id
from app.core.config import settings
from app.db.tenant import TenantCollection


class FakeCollection:
    def __init__(self):
        self.calls = []

    def find(self, query, *args, **kwargs):
        self.calls.append(("find", query))
        return []

    async def find_one(self, query, *args, **kwargs):
        self.calls.append(("find_one", query))
        return None

    async def insert_one(self, document, *args, **kwargs):
        self.calls.append(("insert_one", document))
        return SimpleNamespace(inserted_id="new-id")

    async def update_one(self, query, update, *args, **kwargs):
        self.calls.append(("update_one", query, update))
        return SimpleNamespace(modified_count=1)

    async def delete_many(self, query, *args, **kwargs):
        self.calls.append(("delete_many", query))
        return SimpleNamespace(deleted_count=1)


class TenantCollectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_and_deletes_are_scoped_to_owner(self):
        raw = FakeCollection()
        collection = TenantCollection(raw, "hr-user-1")

        collection.find({"status": "active"})
        await collection.find_one({"_id": "candidate-id"})
        await collection.delete_many({"job_id": "job-id"})

        for call in raw.calls:
            query = call[1]
            self.assertEqual(query["$and"][-1], {"owner_id": "hr-user-1"})

    async def test_inserts_and_updates_cannot_change_record_owner(self):
        raw = FakeCollection()
        collection = TenantCollection(raw, "hr-user-1")

        await collection.insert_one({"name": "Candidate", "owner_id": "attacker"})
        await collection.update_one(
            {"_id": "candidate-id"},
            {"$set": {"name": "Updated", "owner_id": "attacker"}},
        )

        inserted = raw.calls[0][1]
        update = raw.calls[1][2]
        self.assertEqual(inserted["owner_id"], "hr-user-1")
        self.assertEqual(update["$set"]["owner_id"], "hr-user-1")
        self.assertEqual(raw.calls[1][1]["$and"][-1], {"owner_id": "hr-user-1"})


class SupabaseAuthMiddlewareTests(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        self.app.add_middleware(SupabaseAuthMiddleware)

        @self.app.get("/api/private")
        async def private_endpoint():
            return {"owner_id": current_owner_id.get()}

        @self.app.get("/api/health")
        async def health_endpoint():
            return {"status": "ok"}

    def test_api_requires_token_but_health_is_public(self):
        client = TestClient(self.app)

        self.assertEqual(client.get("/api/private").status_code, 401)
        self.assertEqual(client.get("/api/health").status_code, 200)

    def test_valid_supabase_hs256_token_sets_tenant_identity(self):
        issuer = "https://hirewise-test.supabase.co/auth/v1"
        token = jwt.encode(
            {
                "sub": "hr-user-1",
                "aud": "authenticated",
                "iss": issuer,
                "exp": int(time.time()) + 60,
            },
            "unit-test-secret-for-supabase-auth",
            algorithm="HS256",
        )
        client = TestClient(self.app)

        with patch.object(settings, "SUPABASE_URL", "https://hirewise-test.supabase.co"), patch.object(
            settings, "SUPABASE_JWT_SECRET", "unit-test-secret-for-supabase-auth"
        ):
            response = client.get(
                "/api/private",
                headers={"Authorization": f"Bearer {token}"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"owner_id": "hr-user-1"})

    def test_wrong_audience_token_is_rejected(self):
        issuer = "https://hirewise-test.supabase.co/auth/v1"
        token = jwt.encode(
            {
                "sub": "hr-user-1",
                "aud": "other",
                "iss": issuer,
                "exp": int(time.time()) + 60,
            },
            "unit-test-secret-for-supabase-auth",
            algorithm="HS256",
        )
        client = TestClient(self.app)

        with patch.object(settings, "SUPABASE_URL", "https://hirewise-test.supabase.co"), patch.object(
            settings, "SUPABASE_JWT_SECRET", "unit-test-secret-for-supabase-auth"
        ):
            response = client.get(
                "/api/private",
                headers={"Authorization": f"Bearer {token}"},
            )

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
