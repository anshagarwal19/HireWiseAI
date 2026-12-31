from copy import deepcopy
from typing import Any, Mapping, Optional


TENANT_COLLECTIONS = {
    "jobs",
    "candidates",
    "evaluations",
    "interviews",
    "onboarding",
    "recruiter_memory",
    "runs",
}


def _scoped_filter(query: Optional[Mapping[str, Any]], owner_id: str) -> dict:
    return {"$and": [dict(query or {}), {"owner_id": owner_id}]}


def _owned_update(update: Mapping[str, Any], owner_id: str) -> dict:
    result = deepcopy(dict(update))
    if any(str(key).startswith("$") for key in result):
        for operator, values in result.items():
            if isinstance(values, dict):
                values.pop("owner_id", None)
        result.setdefault("$set", {})["owner_id"] = owner_id
    else:
        result["owner_id"] = owner_id
    return result


class TenantCollection:
    def __init__(self, collection, owner_id: str):
        self._collection = collection
        self._owner_id = owner_id

    def __getattr__(self, name):
        return getattr(self._collection, name)

    def find(self, query=None, *args, **kwargs):
        return self._collection.find(_scoped_filter(query, self._owner_id), *args, **kwargs)

    async def find_one(self, query=None, *args, **kwargs):
        return await self._collection.find_one(
            _scoped_filter(query, self._owner_id), *args, **kwargs
        )

    async def insert_one(self, document, *args, **kwargs):
        owned = deepcopy(dict(document))
        owned["owner_id"] = self._owner_id
        return await self._collection.insert_one(owned, *args, **kwargs)

    async def insert_many(self, documents, *args, **kwargs):
        owned = []
        for document in documents:
            item = deepcopy(dict(document))
            item["owner_id"] = self._owner_id
            owned.append(item)
        return await self._collection.insert_many(owned, *args, **kwargs)

    async def update_one(self, query, update, *args, **kwargs):
        return await self._collection.update_one(
            _scoped_filter(query, self._owner_id),
            _owned_update(update, self._owner_id),
            *args,
            **kwargs,
        )

    async def update_many(self, query, update, *args, **kwargs):
        return await self._collection.update_many(
            _scoped_filter(query, self._owner_id),
            _owned_update(update, self._owner_id),
            *args,
            **kwargs,
        )

    async def replace_one(self, query, replacement, *args, **kwargs):
        owned = deepcopy(dict(replacement))
        owned["owner_id"] = self._owner_id
        return await self._collection.replace_one(
            _scoped_filter(query, self._owner_id), owned, *args, **kwargs
        )

    async def delete_one(self, query, *args, **kwargs):
        return await self._collection.delete_one(
            _scoped_filter(query, self._owner_id), *args, **kwargs
        )

    async def delete_many(self, query, *args, **kwargs):
        return await self._collection.delete_many(
            _scoped_filter(query, self._owner_id), *args, **kwargs
        )


class TenantDatabase:
    def __init__(self, database, owner_id: str):
        self._database = database
        self._owner_id = owner_id

    def __getattr__(self, name):
        value = getattr(self._database, name)
        if name in TENANT_COLLECTIONS:
            return TenantCollection(value, self._owner_id)
        return value

    def __getitem__(self, name):
        collection = self._database[name]
        if name in TENANT_COLLECTIONS:
            return TenantCollection(collection, self._owner_id)
        return collection
