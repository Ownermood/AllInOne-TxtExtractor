"""Core helper functions for access checks, force-subscribe, and duration parsing."""

from pyrogram.errors import UserNotParticipant
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import config
from Extractor.core import script
from Extractor.core.mongo.plans_db import premium_users, check_premium


async def is_premium_active(user_id):
    """True for owner/sudo, or a user whose premium plan has not expired.

    Reuses the existing plans_db model (expire_date set by /add_premium). Unlike
    chk_user it enforces the expiry date, so lapsed plans no longer count.
    """
    if (
        user_id == config.OWNER_ID
        or user_id == getattr(config, "OWNER_ID2", 0)
        or user_id in config.SUDO_USERS
    ):
        return True
    try:
        data = await check_premium(user_id)
    except Exception:
        return False
    if not data:
        return False
    expire = data.get("expire_date")
    if expire is None:
        return False
    try:
        from datetime import datetime as _dt
        now = _dt.now(expire.tzinfo) if getattr(expire, "tzinfo", None) else _dt.now()
        return expire > now
    except Exception:
        # Malformed/unknown date: don't lock out a user who has a plan on record.
        return True


async def chk_user(query, user_id):
    """Return 0 if user is allowed (owner/sudo/premium), else 1."""
    if user_id == config.OWNER_ID or user_id in config.SUDO_USERS:
        await query.answer("Authorized User!")
        return 0

    users = await premium_users()
    if user_id in users:
        await query.answer("Premium User!!")
        return 0

    await query.answer("Sir, you don't have premium access!!", show_alert=True)
    return 1


async def gen_link(app, chat_id):
    return await app.export_chat_invite_link(chat_id)


async def subscribe(app, message):
    """Enforce force-subscribe only when FORCE_CHANNEL is configured."""
    force_channel = config.FORCE_CHANNEL
    if not force_channel:
        return 0

    try:
        target = int(force_channel) if force_channel.lstrip("-").isdigit() else force_channel.lstrip("@")
        user = await app.get_chat_member(target, message.from_user.id)
        if str(user.status).lower().endswith("kicked") or str(user.status).lower().endswith("banned"):
            await message.reply_text("Sorry Sir, You are Banned.")
            return 1
        return 0
    except UserNotParticipant:
        join_url = (
            f"https://t.me/{force_channel.lstrip('@')}"
            if not force_channel.lstrip("-").isdigit()
            else await gen_link(app, int(force_channel))
        )
        await message.reply_text(
            script.FORCE_MSG.format(message.from_user.mention),
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔗 Join Channel", url=join_url)]]),
        )
        return 1
    except Exception as e:
        await message.reply_text(f"⚠️ Something Went Wrong: {e}")
        return 1


async def get_seconds(time_string):
    """Convert human duration string (e.g. '7 day', '30 min') to seconds."""
    value_str = ""
    index = 0
    ts = str(time_string).strip()
    while index < len(ts) and ts[index].isdigit():
        value_str += ts[index]
        index += 1

    if not value_str:
        return 0

    value = int(value_str)
    unit = ts[index:].strip().lower()

    multipliers = {
        "s": 1,
        "sec": 1,
        "min": 60,
        "m": 60,
        "hour": 3600,
        "h": 3600,
        "day": 86400,
        "d": 86400,
        "month": 86400 * 30,
        "year": 86400 * 365,
    }
    return value * multipliers.get(unit, 0)
