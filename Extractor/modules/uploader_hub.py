"""Unified Uploader Hub — integrates all features from Ownermood/uploder-txt onto Extractor.app.

Includes:
- TXT-to-Video/PDF DRM Uploader (auto-triggers on .txt documents & direct URLs, plus /upload)
- Origin / Graphy Extractor & Login (/origin, /ologin, /odebug, og_* callbacks)
- Converters & YouTube Suite (/t2h, /t2t, /y2t, /ytm, /cookies, /getcookies)
- Interactive Uploader Settings UI (/settings + quality, caption, watermark, thumb, tokens, topic, reset)
- Subscription & Admin Utilities (/add, /remove, /users, /plan, /status, /ping, /clean, /stop, /id, /info, /logs, /reset, /broadusers)
"""

import asyncio
import glob as _glob
import logging
import os
import shutil as _shutil
import sys
import time

from pyrogram import Client, filters
from pyrogram.handlers import MessageHandler
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

# Ensure compat & uploader paths are loaded before importing uploader modules
from Extractor.core import compat  # noqa: F401
from Extractor import app
import config

LOGGER = logging.getLogger("UploaderHub")

# Track chats currently inside an interactive non-DRM command (/t2h, /t2t, /y2t,
# /ytm, /cookies) or /settings prompt so group=5 auto-uploader never collides.
_active_interactive_chats = set()


async def _listen_setting(client: Client, chat_id: int, prompt: Message, timeout: int = 120):
    """Safely listen for a settings reply with timeout and collision guard."""
    _active_interactive_chats.add(chat_id)
    try:
        return await client.listen(chat_id, timeout=timeout)
    except Exception:
        try:
            await prompt.edit_text("⏱️ **Timed out waiting for input.** Please try again from `/settings`.")
        except Exception:
            pass
        return None
    finally:
        _active_interactive_chats.discard(chat_id)

# Lazy/safe imports for uploader engine modules (allows bot to start even if optional media deps are absent)
try:
    from db import db as uploader_db
except Exception as _db_exc:
    LOGGER.warning("Uploader DB unavailable: %s", _db_exc)
    uploader_db = None

try:
    import globals as up_globals
except Exception as _g_exc:
    LOGGER.warning("Uploader globals unavailable: %s", _g_exc)
    up_globals = None


def _is_uploader_admin(user_id: int) -> bool:
    if user_id == config.OWNER_ID or user_id in config.ADMINS:
        return True
    if uploader_db is not None:
        try:
            return bool(uploader_db.is_admin(user_id))
        except Exception:
            pass
    return False


# ── Register Origin / Graphy Extractor & Auth Handlers ────────────────────────
def _register_external_handlers() -> None:
    try:
        import auth as up_auth
        app.add_handler(MessageHandler(up_auth.add_user_cmd, filters.command("add") & filters.private))
        app.add_handler(MessageHandler(up_auth.remove_user_cmd, filters.command("remove") & filters.private))
        app.add_handler(MessageHandler(up_auth.list_users_cmd, filters.command("users") & filters.private))
        app.add_handler(MessageHandler(up_auth.my_plan_cmd, filters.command("plan") & filters.private))
    except Exception as exc:
        LOGGER.warning("Uploader auth commands skipped: %s", exc)

    try:
        import origin_handler
        origin_handler.register_origin_handlers(app)
    except Exception as exc:
        LOGGER.warning("Origin/Graphy handler skipped: %s", exc)


_register_external_handlers()


# ── Interactive Settings Menu Builder ─────────────────────────────────────────
def build_settings_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📝 Caption Style", callback_data="caption_style_command"),
            InlineKeyboardButton("🏷️ File Name Suffix", callback_data="file_name_command"),
        ],
        [
            InlineKeyboardButton("🖼️ Thumbnail", callback_data="thummbnail_command"),
            InlineKeyboardButton("💧 Watermark", callback_data="wattermark_command"),
        ],
        [
            InlineKeyboardButton("🎞️ Video Quality", callback_data="quality_command"),
            InlineKeyboardButton("📂 Topic Mode", callback_data="topic_command"),
        ],
        [
            InlineKeyboardButton("✨ Add Credit", callback_data="add_credit_command"),
            InlineKeyboardButton("🔑 Set Tokens", callback_data="set_token_command"),
        ],
        [
            InlineKeyboardButton("🔄 Reset Settings", callback_data="resset_command"),
            InlineKeyboardButton("🏠 Main Menu", callback_data="home_"),
        ],
    ])


# Per-user uploader settings persisted in the bot DB (Mongo or local json fallback),
# so each user keeps their own settings and they survive a restart. Platform tokens
# are intentionally NOT persisted (credentials stay session-only).
_PERSIST_KEYS = (
    "quality", "res", "raw_text2", "caption", "endfilename",
    "thumb", "vidwatermark", "topic", "CR", "CR_LINK",
)


def _load_user_settings(user_id) -> None:
    """Apply a user's saved uploader settings onto the active globals (no-op if none)."""
    if up_globals is None or uploader_db is None or not user_id:
        return
    try:
        saved = uploader_db.get_user_settings(user_id)
    except Exception:
        return
    for key, val in (saved or {}).items():
        if key in _PERSIST_KEYS:
            setattr(up_globals, key, val)


def _save_user_setting(user_id, key, value) -> None:
    """Persist one uploader setting for a user (best-effort)."""
    if uploader_db is None or not user_id or key not in _PERSIST_KEYS:
        return
    try:
        uploader_db.save_user_setting(user_id, key, value)
    except Exception:
        pass


def build_settings_text() -> str:
    if up_globals is None:
        return "⚙️ **Uploader Settings** — Uploader runtime settings are currently unavailable."
    return (
        "⚙️ **UPLOADER SETTINGS PANEL**\n\n"
        f"• 🎞️ **Quality:** `{up_globals.quality}` (`{up_globals.res}`)\n"
        f"• 📝 **Caption Style:** `{up_globals.caption}`\n"
        f"• 🏷️ **Filename Suffix:** `{up_globals.endfilename}`\n"
        f"• 🖼️ **Thumbnail:** `{up_globals.thumb}`\n"
        f"• 💧 **Watermark:** `{up_globals.vidwatermark}`\n"
        f"• 📂 **Auto Topic:** `{up_globals.topic}`\n"
        f"• ✨ **Credit:** `{up_globals.CR}`\n\n"
        "Tap any button below to customize:"
    )


async def _safe_answer(query, text: str = "", show_alert: bool = False) -> None:
    """Acknowledge callback query safely (ignores expired QUERY_ID_INVALID after mobile reconnects)."""
    try:
        await query.answer(text, show_alert=show_alert)
    except Exception:
        pass


async def _edit_or_reply(cb: CallbackQuery, text: str, reply_markup=None):
    try:
        if cb.message.photo:
            await cb.message.edit_caption(text, reply_markup=reply_markup)
        else:
            await cb.message.edit_text(text, reply_markup=reply_markup, disable_web_page_preview=True)
    except Exception:
        await cb.message.reply_text(text, reply_markup=reply_markup, disable_web_page_preview=True)


# ── Settings Command & Callbacks ──────────────────────────────────────────────
@app.on_message(filters.command(["settings"]) & filters.private)
async def settings_command(_: Client, m: Message):
    _load_user_settings(m.from_user.id if m.from_user else 0)
    await m.reply_text(build_settings_text(), reply_markup=build_settings_markup())


@app.on_callback_query(filters.regex("^setttings$"), group=-1)
async def settings_callback(_: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    _load_user_settings(cb.from_user.id if cb.from_user else 0)
    await _edit_or_reply(cb, build_settings_text(), reply_markup=build_settings_markup())


@app.on_callback_query(filters.regex("^thummbnail_command$"), group=-1)
async def thumbnail_menu_cb(_: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🎬 Video Thumbnail", callback_data="viideo_thumbnail_command")],
        [InlineKeyboardButton("📄 PDF Thumbnail", callback_data="pddf_thumbnail_command")],
        [InlineKeyboardButton("⬅️ Back to Settings", callback_data="setttings")],
    ])
    await _edit_or_reply(cb, "🖼️ **Choose Thumbnail Type:**", reply_markup=kb)


@app.on_callback_query(filters.regex("^wattermark_command$"), group=-1)
async def watermark_menu_cb(_: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🎬 Video Watermark", callback_data="video_watermark_command")],
        [InlineKeyboardButton("📄 PDF Watermark", callback_data="pdf_watermark_command")],
        [InlineKeyboardButton("⬅️ Back to Settings", callback_data="setttings")],
    ])
    await _edit_or_reply(cb, "💧 **Choose Watermark Type:**", reply_markup=kb)


@app.on_callback_query(filters.regex("^set_token_command$"), group=-1)
async def token_menu_cb(_: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📘 Classplus Token", callback_data="cp_token_command"),
            InlineKeyboardButton("⚡ PW Token", callback_data="pw_token_command"),
        ],
        [InlineKeyboardButton("🎯 Careerwill Token", callback_data="cw_token_command")],
        [InlineKeyboardButton("⬅️ Back to Settings", callback_data="setttings")],
    ])
    await _edit_or_reply(cb, "🔑 **Select Platform Token to Configure:**", reply_markup=kb)


@app.on_callback_query(filters.regex("^quality_command$"), group=-1)
async def quality_menu_cb(_: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("144p", callback_data="quality_144"),
            InlineKeyboardButton("240p", callback_data="quality_240"),
            InlineKeyboardButton("360p", callback_data="quality_360"),
        ],
        [
            InlineKeyboardButton("480p", callback_data="quality_480"),
            InlineKeyboardButton("720p", callback_data="quality_720"),
            InlineKeyboardButton("1080p", callback_data="quality_1080"),
        ],
        [InlineKeyboardButton("⬅️ Back to Settings", callback_data="setttings")],
    ])
    await _edit_or_reply(cb, "🎞️ **Select Default Video Quality:**", reply_markup=kb)


_QUALITY_MAP = {
    "quality_144": ("144", "144p", "256x144"),
    "quality_240": ("240", "240p", "426x240"),
    "quality_360": ("360", "360p", "640x360"),
    "quality_480": ("480", "480p", "854x480"),
    "quality_720": ("720", "720p", "1280x720"),
    "quality_1080": ("1080", "1080p", "1920x1080"),
}


@app.on_callback_query(filters.regex(r"^quality_(144|240|360|480|720|1080)$"), group=-1)
async def set_quality_cb(_: Client, cb: CallbackQuery):
    raw_q, label, res = _QUALITY_MAP[cb.data]
    if up_globals is not None:
        up_globals.raw_text2 = raw_q
        up_globals.quality = label
        up_globals.res = res
    uid = cb.from_user.id if cb.from_user else 0
    _save_user_setting(uid, "raw_text2", raw_q)
    _save_user_setting(uid, "quality", label)
    _save_user_setting(uid, "res", res)
    await _safe_answer(cb, f"✅ Quality set to {label}", show_alert=True)
    await _edit_or_reply(cb, build_settings_text(), reply_markup=build_settings_markup())


@app.on_callback_query(filters.regex("^caption_style_command$"), group=-1)
async def caption_style_cb(client: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    prompt = await cb.message.reply_text(
        "📝 Send caption style code: `/cc1`, `/cc2`, `/cc3`, `/cc4`, `/cc5`, or `/d` for default."
    )
    reply = await _listen_setting(client, cb.message.chat.id, prompt)
    if reply is None:
        return
    val = (reply.text or "/cc1").strip()
    if up_globals is not None:
        up_globals.caption = val
    _save_user_setting(cb.from_user.id if cb.from_user else 0, "caption", val)
    await prompt.edit_text(f"✅ Caption style updated to `{val}`.")


@app.on_callback_query(filters.regex("^file_name_command$"), group=-1)
async def filename_suffix_cb(client: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    prompt = await cb.message.reply_text(
        "🏷️ Send custom filename suffix text (or send `/d` to reset to default):"
    )
    reply = await _listen_setting(client, cb.message.chat.id, prompt)
    if reply is None:
        return
    val = (reply.text or "/d").strip()
    if up_globals is not None:
        up_globals.endfilename = val
    _save_user_setting(cb.from_user.id if cb.from_user else 0, "endfilename", val)
    await prompt.edit_text(f"✅ Filename suffix updated to `{val}`.")


@app.on_callback_query(filters.regex("^viideo_thumbnail_command$"), group=-1)
async def video_thumb_cb(client: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    prompt = await cb.message.reply_text(
        "🖼️ Send a **Thumbnail Image URL**, or upload a photo, or send `/d` for default:"
    )
    reply = await _listen_setting(client, cb.message.chat.id, prompt)
    if reply is None:
        return
    if reply.photo:
        path = await reply.download(file_name="custom_thumb.jpg")
        val = path
    else:
        val = (reply.text or "/d").strip()
    if up_globals is not None:
        up_globals.thumb = val
    _save_user_setting(cb.from_user.id if cb.from_user else 0, "thumb", val)
    await prompt.edit_text(f"✅ Video thumbnail updated to `{val}`.")


@app.on_callback_query(filters.regex("^pddf_thumbnail_command$"), group=-1)
async def pdf_thumb_cb(_: Client, cb: CallbackQuery):
    await _safe_answer(cb, "PDF thumbnail uses the active video/custom thumbnail.", show_alert=True)


@app.on_callback_query(filters.regex("^add_credit_command$"), group=-1)
async def add_credit_cb(client: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    prompt = await cb.message.reply_text(
        "✨ Send your **Credit Name** (or `Name | https://t.me/channel` to set both name & link):"
    )
    reply = await _listen_setting(client, cb.message.chat.id, prompt)
    if reply is None:
        return
    raw = (reply.text or "").strip()
    uid = cb.from_user.id if cb.from_user else 0
    if up_globals is not None and raw:
        if "|" in raw:
            name, link = [p.strip() for p in raw.split("|", 1)]
            up_globals.CR = name
            up_globals.CR_LINK = link
            _save_user_setting(uid, "CR", name)
            _save_user_setting(uid, "CR_LINK", link)
        else:
            up_globals.CR = raw
            _save_user_setting(uid, "CR", raw)
    await prompt.edit_text(f"✅ Credit updated to `{up_globals.CR if up_globals else raw}`.")


@app.on_callback_query(filters.regex("^(cp|pw|cw)_token_command$"), group=-1)
async def set_platform_token_cb(client: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    platform = cb.data.split("_")[0].upper()
    prompt = await cb.message.reply_text(f"🔑 Send your **{platform} Access Token**:")
    reply = await _listen_setting(client, cb.message.chat.id, prompt)
    if reply is None:
        return
    token = (reply.text or "").strip()
    if up_globals is not None and token:
        if platform == "CP":
            up_globals.cptoken = token
        elif platform == "PW":
            up_globals.pwtoken = token
        elif platform == "CW":
            up_globals.cwtoken = token
    try:
        await reply.delete()
    except Exception:
        pass
    await prompt.edit_text(f"✅ **{platform} Token** saved for this session.")


@app.on_callback_query(filters.regex("^video_watermark_command$"), group=-1)
async def video_watermark_cb(client: Client, cb: CallbackQuery):
    await _safe_answer(cb)
    prompt = await cb.message.reply_text(
        "💧 Send your **Video Watermark Text** (or `/d` to disable watermark):"
    )
    reply = await _listen_setting(client, cb.message.chat.id, prompt)
    if reply is None:
        return
    val = (reply.text or "/d").strip()
    if up_globals is not None:
        up_globals.vidwatermark = val
    _save_user_setting(cb.from_user.id if cb.from_user else 0, "vidwatermark", val)
    await prompt.edit_text(f"✅ Video watermark set to `{val}`.")


@app.on_callback_query(filters.regex("^pdf_watermark_command$"), group=-1)
async def pdf_watermark_cb(_: Client, cb: CallbackQuery):
    await _safe_answer(cb, "PDF watermark uses your active watermark text setting.", show_alert=True)


@app.on_callback_query(filters.regex("^topic_command$"), group=-1)
async def topic_toggle_cb(_: Client, cb: CallbackQuery):
    uid = cb.from_user.id if cb.from_user else 0
    if up_globals is not None:
        _load_user_settings(uid)
        up_globals.topic = "/no" if up_globals.topic == "/yes" else "/yes"
        state = "Enabled ✅" if up_globals.topic == "/yes" else "Disabled ❌"
        _save_user_setting(uid, "topic", up_globals.topic)
    else:
        state = "Unavailable"
    await _safe_answer(cb, f"Auto Topic Mode: {state}", show_alert=True)
    await _edit_or_reply(cb, build_settings_text(), reply_markup=build_settings_markup())


@app.on_callback_query(filters.regex("^resset_command$"), group=-1)
async def reset_settings_cb(_: Client, cb: CallbackQuery):
    uid = cb.from_user.id if cb.from_user else 0
    if up_globals is not None:
        _defaults = {
            "caption": "/cc1",
            "endfilename": "/d",
            "thumb": "/d",
            "CR": config.CREDIT,
            "CR_LINK": config.CREDIT_LINK,
            "vidwatermark": "/d",
            "raw_text2": "480",
            "quality": "480p",
            "res": "854x480",
            "topic": "/yes",
        }
        for _k, _v in _defaults.items():
            setattr(up_globals, _k, _v)
            _save_user_setting(uid, _k, _v)
    await _safe_answer(cb, "🔄 Uploader settings reset to defaults!", show_alert=True)
    await _edit_or_reply(cb, build_settings_text(), reply_markup=build_settings_markup())


# ── Uploader, Converters & YouTube Commands ───────────────────────────────────
@app.on_message(filters.command(["upload"]) & filters.private)
async def upload_prompt_cmd(_: Client, m: Message):
    await m.reply_text(
        "🎬 **TXT-to-Video / PDF DRM Uploader**\n\n"
        "Directly send any **`.txt` batch file** or a **direct video/PDF URL** in this chat to start downloading & uploading!\n\n"
        "• Customize quality, thumbnail, watermark & tokens via `/settings`\n"
        "• Cancel an active upload anytime with `/stop`"
    )


@app.on_message(filters.command(["t2h"]))
async def call_html_handler(bot: Client, message: Message):
    _active_interactive_chats.add(message.chat.id)
    try:
        from html_handler import html_handler
        await html_handler(bot, message)
    except Exception as exc:
        await message.reply_text(f"❌ **TXT-to-HTML Error:** `{exc}`")
    finally:
        _active_interactive_chats.discard(message.chat.id)


@app.on_message(filters.command(["t2t"]))
async def call_text_to_txt(bot: Client, m: Message):
    _active_interactive_chats.add(m.chat.id)
    try:
        from text_handler import text_to_txt
        await text_to_txt(bot, m)
    except Exception as exc:
        await m.reply_text(f"❌ **Text-to-TXT Error:** `{exc}`")
    finally:
        _active_interactive_chats.discard(m.chat.id)


@app.on_message(filters.command(["y2t"]))
async def call_y2t_handler(bot: Client, m: Message):
    _active_interactive_chats.add(m.chat.id)
    try:
        from youtube_handler import y2t_handler
        await y2t_handler(bot, m)
    except Exception as exc:
        await m.reply_text(f"❌ **YouTube-to-TXT Error:** `{exc}`")
    finally:
        _active_interactive_chats.discard(m.chat.id)


@app.on_message(filters.command(["ytm"]))
async def call_ytm_handler(bot: Client, m: Message):
    _active_interactive_chats.add(m.chat.id)
    try:
        from youtube_handler import ytm_handler
        await ytm_handler(bot, m)
    except Exception as exc:
        await m.reply_text(f"❌ **YouTube MP3 Error:** `{exc}`")
    finally:
        _active_interactive_chats.discard(m.chat.id)


@app.on_message(filters.command(["cookies"]) & filters.private)
async def call_cookies_handler(client: Client, m: Message):
    _active_interactive_chats.add(m.chat.id)
    try:
        from youtube_handler import cookies_handler
        await cookies_handler(client, m)
    except Exception as exc:
        await m.reply_text(f"❌ **Cookies Error:** `{exc}`")
    finally:
        _active_interactive_chats.discard(m.chat.id)


@app.on_message(filters.command(["getcookies"]) & filters.private)
async def call_getcookies_handler(client: Client, m: Message):
    if not _is_uploader_admin(m.chat.id):
        await m.reply_text("❌ **This command is only available to admins.**")
        return
    try:
        from youtube_handler import getcookies_handler
        await getcookies_handler(client, m)
    except Exception as exc:
        await m.reply_text(f"❌ **Get Cookies Error:** `{exc}`")


# ── Utilities: /id, /info, /logs, /stop, /clean, /status, /ping, /reset ──────
@app.on_message(filters.command(["id"]))
async def id_command(_: Client, message: Message):
    chat_id = message.chat.id
    user_id = message.from_user.id if message.from_user else chat_id
    await message.reply_text(
        f"🪪 **ID Details**\n\n"
        f"• **Your User ID:** `{user_id}`\n"
        f"• **Current Chat ID:** `{chat_id}`"
    )


@app.on_message(filters.private & filters.command(["info"]))
async def info_command(_: Client, m: Message):
    u = m.from_user
    role = "Admin 👑" if _is_uploader_admin(u.id) else "User 👤"
    await m.reply_text(
        f"ℹ️ **User Information**\n\n"
        f"• **Name:** {u.first_name} {u.last_name or ''}\n"
        f"• **Username:** @{u.username or 'N/A'}\n"
        f"• **User ID:** `{u.id}`\n"
        f"• **Role:** {role}"
    )


@app.on_message(filters.command(["logs"]) & filters.private)
async def send_logs_cmd(client: Client, m: Message):
    if not _is_uploader_admin(m.chat.id):
        await m.reply_text("❌ Admin only command.")
        return
    for candidate in ("logs.txt", "log.txt"):
        if os.path.exists(candidate):
            await client.send_document(m.chat.id, candidate)
            return
    await m.reply_text("ℹ️ No log file found yet.")


@app.on_message(filters.command(["stop"]) & filters.private)
async def stop_upload_cmd(_: Client, m: Message):
    if up_globals is None:
        await m.reply_text("ℹ️ Uploader engine is not active.")
        return
    if not up_globals.processing_request:
        await m.reply_text("ℹ️ No active download/upload process right now.")
        return
    up_globals.cancel_requested = True
    up_globals.processing_request = False
    await m.reply_text("🛑 **Stop requested!** Active download/upload task will halt shortly.")


@app.on_message(filters.command(["reset"]) & filters.private)
async def reset_cmd(_: Client, m: Message):
    if not _is_uploader_admin(m.chat.id):
        await m.reply_text("❌ Admin only command.")
        return
    await m.reply_text("🔄 **Restarting bot process...**")
    os.execl(sys.executable, sys.executable, *sys.argv)


@app.on_message(filters.command(["broadusers"]) & filters.private)
async def broadusers_cmd(client: Client, message: Message):
    if not _is_uploader_admin(message.chat.id):
        await message.reply_text("❌ Admin only command.")
        return
    try:
        from broadcast import broadusers_handler
        await broadusers_handler(client, message)
    except Exception as exc:
        await message.reply_text(f"❌ Error: `{exc}`")


@app.on_message(filters.command(["status", "ping"]) & filters.private)
async def status_command(_: Client, m: Message):
    dl_size = (
        sum(
            os.path.getsize(f)
            for f in _glob.glob("downloads/**/*", recursive=True)
            if os.path.isfile(f)
        )
        if os.path.exists("downloads")
        else 0
    )
    active = bool(up_globals and up_globals.processing_request)

    try:
        import psutil

        cpu = psutil.cpu_percent(interval=0.2)
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        uptime = time.time() - psutil.boot_time()
        h = int(uptime // 3600)
        mn = int((uptime % 3600) // 60)

        text = (
            "⚡ **Bot System Status** ⚡\n\n"
            f"🖥️ **CPU:** `{cpu:.1f}%`\n"
            f"🧠 **RAM:** `{ram.percent:.1f}%` (`{ram.used // 1024**2} MB` / `{ram.total // 1024**2} MB`)\n"
            f"💾 **Disk Free:** `{disk.free // 1024**3} GB` (`{disk.percent:.1f}%` used)\n"
            f"📂 **Downloads Temp:** `{dl_size // 1024**2} MB`\n"
            f"⏱️ **System Uptime:** `{h}h {mn}m`\n"
            f"🔄 **Active Upload:** `{'Yes 🔴' if active else 'Idle 🟢'}`"
        )
    except Exception:
        text = (
            "⚡ **Bot Status: Online 🟢**\n\n"
            f"📂 **Downloads Temp:** `{dl_size // 1024**2} MB`\n"
            f"🔄 **Active Upload:** `{'Yes 🔴' if active else 'Idle 🟢'}`"
        )

    await m.reply_text(text)


@app.on_message(filters.command(["clean"]) & filters.private)
async def clean_command(_: Client, m: Message):
    if not _is_uploader_admin(m.chat.id):
        await m.reply_text("❌ Admin only command.")
        return

    removed = 0
    for pattern in ("*.mp4", "*.mkv", "*.pdf", "*.m4a", "*.webm", "*.mp3", "*.part", "*.ytdl"):
        for f in _glob.glob(pattern):
            try:
                if os.path.isfile(f):
                    os.remove(f)
                    removed += 1
            except OSError:
                pass
    for folder_pat in ("downloads", "temp_zip_*"):
        for folder in _glob.glob(folder_pat):
            try:
                if os.path.isdir(folder):
                    _shutil.rmtree(folder, ignore_errors=True)
                    removed += 1
            except OSError:
                pass
    await m.reply_text(f"🧹 **Cleanup Complete!** Removed `{removed}` temporary items.")


# ── Auto-Trigger DRM Uploader on .txt files or direct URLs (low priority group=5) ─
@app.on_message(
    filters.private & (filters.document | (filters.text & ~filters.regex(r"^[/~?!]"))),
    group=5,
)
async def call_drm_handler(bot: Client, m: Message):
    # Avoid intercepting user replies while an upload job or interactive command is running
    if m.chat.id in _active_interactive_chats:
        return
    if up_globals is not None and up_globals.processing_request:
        return

    # Only process .txt documents or direct URLs so random casual text doesn't spam users
    if m.document:
        fname = (m.document.file_name or "").lower()
        if not fname.endswith(".txt"):
            return
    elif m.text:
        t = m.text.strip()
        if not (t.startswith("http://") or t.startswith("https://") or "://" in t):
            return

    # Premium gate: only owner / sudo / active-premium users may run downloads.
    user_id = m.from_user.id if m.from_user else 0
    try:
        from Extractor.core.func import is_premium_active
        allowed = await is_premium_active(user_id)
    except Exception:
        allowed = False
    if not allowed:
        try:
            from Extractor.core import ux
            await m.reply_text(
                ux.card(
                    "🔒 PREMIUM REQUIRED",
                    "Downloading is available to premium members only.\n"
                    "Send /myplan to check your plan, or contact the owner for access.\n"
                    f"{ux.credit_link()}"
                )
            )
        except Exception:
            await m.reply_text(
                "🔒 Downloading is available to premium members only. Contact the owner for access."
            )
        return

    # Load this user's persisted settings so the job uses their own quality /
    # thumbnail / caption / watermark (the DRM path runs one request at a time).
    _load_user_settings(user_id)

    try:
        LOGGER.info("Starting DRM uploader for chat=%s (%s)", m.chat.id, "txt-doc" if m.document else "direct-url")
        from drm_handler import drm_handler
        await drm_handler(bot, m)
    except Exception as exc:
        if up_globals is not None:
            up_globals.processing_request = False
        LOGGER.exception("DRM Uploader Error in chat=%s: %s", m.chat.id, exc)
        await m.reply_text(f"❌ **DRM Uploader Error:** `{exc}`")


# ── Background Auto-Cleanup Task ──────────────────────────────────────────────
async def auto_cleanup_loop():
    """Periodically remove stale downloaded media older than 1 hour."""
    while True:
        await asyncio.sleep(1800)
        now = time.time()
        for pattern in ("*.mp4", "*.mkv", "*.pdf", "*.m4a", "*.webm", "*.mp3"):
            for f in _glob.glob(pattern):
                try:
                    if os.path.isfile(f) and (now - os.path.getmtime(f)) > 3600:
                        os.remove(f)
                except OSError:
                    pass
        for folder_pat in ("downloads", "temp_zip_*"):
            for folder in _glob.glob(folder_pat):
                try:
                    if os.path.isdir(folder) and (now - os.path.getmtime(folder)) > 3600:
                        _shutil.rmtree(folder, ignore_errors=True)
                except OSError:
                    pass
