"""Patched /forward module — Channel-to-channel safe message range forwarder.

Incorporates Gemini's merged patch:
- Safe forwarded message validation (checks `forward_from_chat` & `forward_from_message_id`)
- Reversed range normalization (`min(start_id, end_id)` .. `max(start_id, end_id)`)
- `msg2` validation ensuring both start & end belong to the same source channel
- FloodWait handling & Pyrogram v2 compatibility
"""

import asyncio
from pyrogram import Client, filters
from pyrogram.errors import FloodWait
from pyrogram.types import Message

import config
from Extractor import app


async def safe_forward_range(
    client, from_chat_id: int, to_chat_id: int, start_id: int, end_id: int
) -> int:
    """Copy messages from `from_chat_id` to `to_chat_id` across `[start_id, end_id]` safely."""
    low, high = min(start_id, end_id), max(start_id, end_id)
    forwarded = 0
    for msg_id in range(low, high + 1):
        try:
            msg = await client.get_messages(from_chat_id, msg_id)
            if not msg or getattr(msg, "empty", False):
                continue
            sent = await msg.copy(to_chat_id)
            if sent:
                forwarded += 1
        except FloodWait as exc:
            await asyncio.sleep(getattr(exc, "value", getattr(exc, "x", 5)))
            try:
                msg = await client.get_messages(from_chat_id, msg_id)
                if msg and not getattr(msg, "empty", False):
                    sent = await msg.copy(to_chat_id)
                    if sent:
                        forwarded += 1
            except Exception:
                continue
        except Exception:
            continue
    return forwarded


def _extract_forward_origin(msg: Message):
    """Return (chat_id, message_id) from a forwarded channel message, or (None, None)."""
    chat = getattr(msg, "forward_from_chat", None)
    msg_id = getattr(msg, "forward_from_message_id", None)
    if chat and msg_id is not None:
        return chat.id, int(msg_id)
    return None, None


@app.on_message(
    filters.private
    & filters.incoming
    & filters.command(["forward", "cforward"], prefixes=config.PREFIXES)
)
async def forward_range_handler(bot: Client, m: Message):
    # Authorization check if AUTH_USERS / OWNER_ID configured (supports both direct cmd & inline button click)
    actor_id = m.chat.id if (not m.from_user or getattr(m.from_user, "is_bot", False)) else m.from_user.id
    if config.AUTH_USERS and actor_id not in config.AUTH_USERS and actor_id != config.OWNER_ID:
        await m.reply_text("❌ You are not authorized to use `/forward`.")
        return

    ask_fn = getattr(bot, "ask", None) or bot.listen

    if getattr(bot, "ask", None):
        target_msg = await bot.ask(
            m.chat.id,
            "**Forward any message from the Target channel**\n"
            "(Bot must be an admin in both source and target channels)",
        )
    else:
        await m.reply_text(
            "**Forward any message from the Target channel**\n"
            "(Bot must be an admin in both source and target channels)"
        )
        target_msg = await bot.listen(m.chat.id)

    t_chat, _ = _extract_forward_origin(target_msg)
    if not t_chat:
        await m.reply_text("❌ Invalid target message. Please forward a message directly from the **target channel**.")
        return

    if getattr(bot, "ask", None):
        msg1 = await bot.ask(m.chat.id, "**Forward the Starting Message from the Source channel**")
        msg2 = await bot.ask(m.chat.id, "**Forward the Ending Message from the same Source channel**")
    else:
        await m.reply_text("**Forward the Starting Message from the Source channel**")
        msg1 = await bot.listen(m.chat.id)
        await m.reply_text("**Forward the Ending Message from the same Source channel**")
        msg2 = await bot.listen(m.chat.id)

    i_chat1, s_msg = _extract_forward_origin(msg1)
    i_chat2, e_msg = _extract_forward_origin(msg2)

    if not i_chat1 or s_msg is None:
        await m.reply_text("❌ Invalid starting message. Please forward a channel post.")
        return
    if not i_chat2 or e_msg is None:
        await m.reply_text("❌ Invalid ending message. Please forward a channel post from the same source channel.")
        return
    if i_chat1 != i_chat2:
        await m.reply_text("❌ Starting and ending messages must be forwarded from the **same source channel**.")
        return

    await m.reply_text(
        f"**Forwarding Started** (`{min(s_msg, e_msg)}` → `{max(s_msg, e_msg)}`)\n"
        "Press `/restart` to stop or `/log` to view logs."
    )
    try:
        count = await safe_forward_range(bot, i_chat1, t_chat, s_msg, e_msg)
        await m.reply_text(f"✅ **Done Forwarding!** Copied `{count}` messages.")
    except Exception as exc:
        await m.reply_text(f"❌ **Forwarding Error:** `{exc}`")
