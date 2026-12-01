"""Utility commands (/help, /restart, /log) ported from txtExtractor-master with Pyrogram v2 filters."""

import os
import sys
from pyrogram import Client, filters
from pyrogram.types import Message

import config
from Extractor import app
from Extractor.core import script


def _is_admin(m: Message) -> bool:
    actor_id = m.chat.id if (not m.from_user or getattr(m.from_user, "is_bot", False)) else m.from_user.id
    if not config.AUTH_USERS and not config.OWNER_ID:
        return True
    return actor_id == config.OWNER_ID or actor_id in config.AUTH_USERS or actor_id in config.ADMINS


@app.on_message(filters.command(["help"]))
async def help_handler(_: Client, m: Message):
    await m.reply_text(script.HELP_TXT)


@app.on_message(filters.command(["restart"]))
async def restart_handler(_: Client, m: Message):
    if not _is_admin(m):
        await m.reply_text("❌ Owner/Admin only command.")
        return
    await m.reply_text("🔄 Restarting bot...")
    os.execl(sys.executable, sys.executable, *sys.argv)


@app.on_message(filters.command(["log"]))
async def log_handler(bot: Client, m: Message):
    if not _is_admin(m):
        await m.reply_text("❌ Owner/Admin only command.")
        return
    if not os.path.exists("log.txt"):
        await m.reply_text("ℹ️ `log.txt` does not exist yet.")
        return
    await bot.send_document(m.chat.id, "log.txt")


@app.on_message(filters.command(["exampur"]))
async def exampur_command(bot: Client, m: Message):
    from Extractor.modules.exampur import exampur_txt
    await exampur_txt(bot, m)


@app.on_message(filters.command(["khan"]))
async def khan_command(bot: Client, m: Message):
    from Extractor.modules.khan import khan_login
    await khan_login(bot, m)


@app.on_message(filters.command(["rgvikramjeet"]))
async def rgvikramjeet_command(bot: Client, m: Message):
    from Extractor.modules.rg_vikramjeet import rgvikram_txt
    await rgvikram_txt(bot, m, "rgvikramjeetapi.classx.co.in", "RG Vikramjeet")


@app.on_message(filters.command(["yesofficer"]))
async def yesofficer_command(bot: Client, m: Message):
    from Extractor.modules.appex_v3 import appex_v3_txt
    await appex_v3_txt(bot, m, "yesofficerapi.classx.co.in", "YesOfficer")
