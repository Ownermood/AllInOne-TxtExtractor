"""Auto-post every extracted .txt to the TXT archive channel (TXT_CHANNEL_ID).

Reuses the uploader's forum-topic helpers so, when the archive chat has
Topics on, each app gets its own topic. Failures never break extraction:
if the bot lacks rights the owner is DM'd once and the error is swallowed.
"""
import os
import time as _time

try:
    import config as _cfg
except Exception:
    _cfg = None

# Forum-topic helpers live in the uploader tree (added to sys.path by compat).
try:
    from topic_handler import get_or_create_forum_topic, send_document_with_fallback
except Exception:
    get_or_create_forum_topic = None
    send_document_with_fallback = None

try:
    from db import db as _db
except Exception:
    _db = None

# App display name -> clean hashtag + forum-topic name.
_APP_TAGS = {
    "origin": "Origin", "graphy": "Origin",
    "yesofficer": "YesOfficer", "yes officer": "YesOfficer",
    "appx": "AppX", "appex": "AppX",
    "pw": "PW", "physicswallah": "PW", "physics wallah": "PW",
    "classplus": "Classplus", "cp": "Classplus",
    "adda": "Adda247", "adda247": "Adda247",
    "careerwill": "Careerwill",
    "utkarsh": "Utkarsh", "utk": "Utkarsh",
    "khan": "Khan", "khan global": "Khan",
    "kd": "KDLive", "kdlive": "KDLive",
    "rg": "RGVikramjeet", "vikramjeet": "RGVikramjeet",
}

# Owners already told the archive channel needs rights (dedupe per process).
_RIGHTS_WARNED = set()
_MISSING_RIGHTS_MARKERS = (
    "CHAT_ADMIN_REQUIRED", "CHAT_WRITE_FORBIDDEN", "USER_NOT_PARTICIPANT",
    "CHANNEL_PRIVATE", "NOT ENOUGH RIGHTS", "RIGHTS", "FORBIDDEN", "PEER_ID_INVALID",
    "TOPIC",
)


def _clean_tag(platform: str) -> str:
    base = (platform or "").strip()
    name = _APP_TAGS.get(base.lower())
    if not name:
        # Letters/digits only -> safe hashtag/topic name.
        name = "".join(ch for ch in base if ch.isalnum()) or "TXT"
    return name


def _count_media(file_path: str):
    """Rough video/PDF counts from the generated .txt (one link per line)."""
    vids = pdfs = 0
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                low = line.lower()
                if "http" not in low:
                    continue
                if ".pdf" in low:
                    pdfs += 1
                else:
                    vids += 1
    except Exception:
        pass
    return vids, pdfs


def _build_caption(platform, batch_name, batch_id, vids, pdfs, extracted_by):
    name = _clean_tag(platform)
    date_str = _time.strftime("%d %b %Y")
    credit = extracted_by or (getattr(_cfg, "CREDIT", "") if _cfg else "") or "CLAT OWNER"
    credit_link = (getattr(_cfg, "CREDIT_LINK", "") if _cfg else "") or "https://t.me/CLAT_OWNER"
    credit_html = '<a href="https://t.me/CLAT_OWNER">➥ 🌷 𝐂𝐋𝐀𝐓 𝐎𝐖𝐍𝐄𝐑 🌷</a>'
    lines = [
        f"📚 {batch_name or 'Batch'}",
        "━━━━━━━━━━━━━━━",
        f"🏷 App: {name}",
    ]
    if batch_id:
        lines.append(f"🆔 Batch ID: {batch_id}")
    lines.append(f"🎬 Videos: {vids}   📄 PDFs: {pdfs}")
    lines.append(f"📅 {date_str}")
    lines.append(f"✦ Extracted By: {credit_html}")
    lines.append("")
    lines.append(f"#{name} #CLAT_OWNER")
    return "\n".join(lines)


async def archive_txt(app, file_path, platform, *, batch_name=None, batch_id=None, extracted_by=None):
    """Best-effort: post `file_path` to the archive channel. Never raises."""
    try:
        chat_id = int(getattr(_cfg, "TXT_CHANNEL_ID", 0) or 0) if _cfg else 0
    except Exception:
        chat_id = 0
    if not chat_id:
        return
    if not file_path or not os.path.exists(file_path) or os.path.getsize(file_path) <= 0:
        return

    if not batch_name:
        # Derive a readable batch name from the file name when none is given.
        stem = os.path.splitext(os.path.basename(file_path))[0]
        batch_name = stem.replace("_", " ").strip() or None

    vids, pdfs = _count_media(file_path)
    caption = _build_caption(platform, batch_name, batch_id, vids, pdfs, extracted_by)
    topic_name = _clean_tag(platform)
    bot_username = (getattr(_cfg, "BOT_USERNAME", "") if _cfg else "") or "bot"

    try:
        thread_id = None
        if get_or_create_forum_topic is not None and _db is not None:
            try:
                thread_id = await get_or_create_forum_topic(_db, bot_username, chat_id, topic_name)
            except Exception:
                thread_id = None
        if thread_id and send_document_with_fallback is not None:
            await send_document_with_fallback(app, chat_id, file_path, caption, thread_id, parse_mode="html")
        else:
            await app.send_document(chat_id, file_path, caption=caption, parse_mode="html")
    except Exception as exc:
        await _warn_owner_once(app, chat_id, exc)


async def _warn_owner_once(app, chat_id, exc):
    if chat_id in _RIGHTS_WARNED:
        return
    _RIGHTS_WARNED.add(chat_id)
    marker = f"{type(exc).__name__} {exc}".upper()
    looks_like_rights = any(m in marker for m in _MISSING_RIGHTS_MARKERS)
    owner = int(getattr(_cfg, "OWNER_ID", 0) or 0) if _cfg else 0
    if not owner:
        print(f"TXT archive send failed for {chat_id}: {exc}")
        return
    try:
        if looks_like_rights:
            txt = (
                f"⚠️ TXT archive channel `{chat_id}` me post nahi kar paaya.\n"
                "Bot ko us channel me **admin** banao (Post Messages + Manage Topics "
                "rights), phir extract karo. Aapka extraction normal chal raha hai."
            )
        else:
            txt = (
                f"⚠️ TXT archive channel `{chat_id}` me post fail: `{str(exc)[:150]}`\n"
                "Aapka extraction normal chal raha hai."
            )
        await app.send_message(owner, txt)
    except Exception:
        pass
