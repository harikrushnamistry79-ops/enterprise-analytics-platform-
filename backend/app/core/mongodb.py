from __future__ import annotations

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.core.config import settings


class MongoManager:
    client: AsyncIOMotorClient | None = None
    db: AsyncIOMotorDatabase | None = None


mongo_manager = MongoManager()


async def init_mongo() -> None:
    if mongo_manager.client is None:
        mongo_manager.client = AsyncIOMotorClient(
            settings.effective_mongo_url,
            serverSelectionTimeoutMS=3000,
        )
        mongo_manager.db = mongo_manager.client[settings.MONGO_DB]


async def close_mongo() -> None:
    if mongo_manager.client is not None:
        mongo_manager.client.close()
        mongo_manager.client = None
        mongo_manager.db = None


def get_mongo_db() -> AsyncIOMotorDatabase:
    if mongo_manager.db is None:
        raise RuntimeError("MongoDB client has not been initialized.")
    return mongo_manager.db


async def ensure_mongo_indexes() -> None:
    """Create multi-tenant indexes on MongoDB collections."""
    db = get_mongo_db()
    await db["raw_json_records"].create_index([("company_id", 1), ("dataset_id", 1)])
    await db["dataset_profiles"].create_index(
        [("company_id", 1), ("dataset_id", 1)], unique=True
    )
    await db["ai_chat_sessions"].create_index(
        [("company_id", 1), ("user_id", 1), ("updated_at", -1)]
    )


async def ping_mongo() -> bool:
    if mongo_manager.client is None:
        await init_mongo()
    assert mongo_manager.client is not None
    res = await mongo_manager.client.admin.command("ping")
    return float(res.get("ok", 0)) == 1.0
