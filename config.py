"""Unified configuration for AllInOne-TxtExtractor.

Loads values from environment variables (and `.env` if present).
Exposes both module-level constants (used by Extractor/LUCIFER modules)
and `Config` class attributes (used by legacy txtExtractor plugins).
"""

import os
from os import getenv

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _env_int(name: str, default: int = 0) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_int_list(name: str, default: str = "") -> list[int]:
    raw = os.environ.get(name, default).replace(",", " ").strip()
    result: list[int] = []
    for token in raw.split():
        try:
            result.append(int(token))
        except ValueError:
            continue
    return result


# Run mode: "all" (default combined UI), "extractor" (TXT Downloader only), "uploader" (TXT Uploader only)
BOT_MODE = getenv("BOT_MODE", "all").strip().lower()
if BOT_MODE not in ("all", "extractor", "uploader"):
    BOT_MODE = "all"

# Telegram API credentials (required at runtime)
API_ID = _env_int("API_ID", 0)
API_HASH = getenv("API_HASH", "").strip()
_BASE_BOT_TOKEN = getenv("BOT_TOKEN", "").strip()
EXTRACTOR_BOT_TOKEN = getenv("EXTRACTOR_BOT_TOKEN", "").strip()
UPLOADER_BOT_TOKEN = getenv("UPLOADER_BOT_TOKEN", "").strip()

if BOT_MODE == "extractor" and EXTRACTOR_BOT_TOKEN:
    BOT_TOKEN = EXTRACTOR_BOT_TOKEN
elif BOT_MODE == "uploader" and UPLOADER_BOT_TOKEN:
    BOT_TOKEN = UPLOADER_BOT_TOKEN
else:
    BOT_TOKEN = _BASE_BOT_TOKEN

# Bot branding & identity
BOT_USERNAME = getenv("BOT_USERNAME", "").strip()
ADMIN_BOT_USERNAME = getenv("ADMIN_BOT_USERNAME", BOT_USERNAME.lstrip("@")).strip()
BOT_TEXT = getenv("BOT_TEXT", "All-in-One Extractor & Uploader Bot").strip()
CREDIT = getenv("CREDIT", "CLAT OWNER").strip()
CREDIT_LINK = getenv("CREDIT_LINK", "https://t.me/CLAT_OWNER").strip()
THUMB_URL = getenv("THUMB_URL", "").strip()
BOT_PHOTO_URL = getenv("BOT_PHOTO_URL", THUMB_URL).strip()
join = getenv("JOIN_TEXT", "").strip()
COOKIES_FILE_PATH = getenv("COOKIES_FILE_PATH", getenv("cookies_file_path", "youtube_cookies.txt")).strip()

# Access control & channels
OWNER_ID = _env_int("OWNER_ID", 0)
OWNER_ID2 = _env_int("OWNER_ID2", 0)
SUDO_USERS = _env_int_list("SUDO_USERS")
for _owner in (OWNER_ID, OWNER_ID2):
    if _owner and _owner not in SUDO_USERS:
        SUDO_USERS.append(_owner)

ADMINS = list(SUDO_USERS)

AUTH_USERS_STR = getenv("AUTH_USERS", "").strip()
AUTH_USERS = _env_int_list("AUTH_USERS")
for uid in SUDO_USERS:
    if uid not in AUTH_USERS:
        AUTH_USERS.append(uid)

# Channels & logs (0 means disabled)
CHANNEL_ID = _env_int("CHANNEL_ID", 0)
CHANNEL_ID2 = _env_int("CHANNEL_ID2", CHANNEL_ID)
PREMIUM_LOGS = _env_int("PREMIUM_LOGS", CHANNEL_ID)
# TXT archive channel: every extracted .txt is also auto-posted here. 0 = off.
TXT_CHANNEL_ID = _env_int("TXT_CHANNEL_ID", 0)
FORCE_CHANNEL = getenv("FORCE_CHANNEL", "").strip()

# Optional MongoDB connection string (falls back to local JSON / in-memory store if empty)
MONGO_URL = getenv("MONGO_URL", "").strip()
DATABASE_NAME = getenv("DATABASE_NAME", "allinone_bot").strip()

# Optional Unsplash credentials
UNSPLASH_ACCESS_KEY = getenv("UNSPLASH_ACCESS_KEY", "").strip()
UNSPLASH_QUERY = getenv("UNSPLASH_QUERY", "minimal abstract").strip()

# Command prefixes & web keep-alive port
PREFIXES = ["/", "~", "?", "!"]
PORT = _env_int("PORT", 8080)
ENABLE_KEEP_ALIVE = getenv("ENABLE_KEEP_ALIVE", "1").strip().lower() not in ("0", "false", "no")


class Config:
    """Legacy Config class interface for txtExtractor-master compatibility."""

    BOT_TOKEN = BOT_TOKEN
    API_ID = API_ID
    API_HASH = API_HASH
    AUTH_USERS = AUTH_USERS_STR or ",".join(str(x) for x in AUTH_USERS)
    OWNER_ID = OWNER_ID
    CHANNEL_ID = CHANNEL_ID
    PREMIUM_LOGS = PREMIUM_LOGS
    MONGO_URL = MONGO_URL
