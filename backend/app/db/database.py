from pymongo import AsyncMongoClient
from typing import Optional

from app.core.config import settings
from app.core.auth import current_owner_id
from app.db.tenant import TenantDatabase

client: Optional[AsyncMongoClient] = None


def get_database():
    """Get the MongoDB database instance."""
    global client
    if not settings.MONGODB_URI:
        raise RuntimeError("MONGODB_URI is not configured")
    if client is None:
        client = AsyncMongoClient(
            settings.MONGODB_URI,
            serverSelectionTimeoutMS=3000,
        )
    database = client[settings.mongo_db_name]
    owner_id = current_owner_id.get()
    return TenantDatabase(database, owner_id) if owner_id else database


async def close_database():
    """Close the MongoDB client when one was initialized."""
    global client
    if client is not None:
        await client.close()
        client = None
