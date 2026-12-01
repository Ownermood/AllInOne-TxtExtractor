"""Premium plans database with graceful in-memory fallback when MONGO_URL is unset."""

from config import MONGO_URL

_memory_premium: dict[int, dict] = {}
db = None

if MONGO_URL:
    try:
        from motor.motor_asyncio import AsyncIOMotorClient as MongoCli
        _mongo = MongoCli(MONGO_URL)
        db = _mongo.premium.premium_db
    except Exception:
        db = None


async def add_premium(user_id, expire_date):
    if db is None:
        _memory_premium[user_id] = {"_id": user_id, "expire_date": expire_date}
        return
    data = await check_premium(user_id)
    if data and data.get("_id"):
        await db.update_one({"_id": user_id}, {"$set": {"expire_date": expire_date}})
    else:
        await db.insert_one({"_id": user_id, "expire_date": expire_date})


async def remove_premium(user_id):
    if db is None:
        _memory_premium.pop(user_id, None)
        return
    await db.delete_one({"_id": user_id})


async def check_premium(user_id):
    if db is None:
        return _memory_premium.get(user_id)
    return await db.find_one({"_id": user_id})


async def premium_users():
    if db is None:
        return list(_memory_premium.keys())
    id_list = []
    async for data in db.find():
        id_list.append(data["_id"])
    return id_list
