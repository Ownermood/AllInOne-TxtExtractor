"""Users database with graceful in-memory fallback when MONGO_URL is unset."""

from config import MONGO_URL

_memory_users: set[int] = set()
db = None

if MONGO_URL:
    try:
        from motor.motor_asyncio import AsyncIOMotorClient as MongoCli
        _mongo = MongoCli(MONGO_URL)
        db = _mongo.users.users_db
    except Exception:
        db = None


async def get_users():
    if db is None:
        return sorted(_memory_users)
    user_list = []
    async for user in db.users.find({"user": {"$gt": 0}}):
        user_list.append(user["user"])
    return user_list


async def get_user(user):
    users = await get_users()
    return user in users


async def add_user(user):
    if db is None:
        _memory_users.add(int(user))
        return
    users = await get_users()
    if user in users:
        return
    await db.users.insert_one({"user": user})


async def del_user(user):
    if db is None:
        _memory_users.discard(int(user))
        return
    users = await get_users()
    if user not in users:
        return
    await db.users.delete_one({"user": user})
