"""Extractor package initialization — Python 3.14 & Termux compatible."""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

# Apply Python 3.14 event loop fix, ~/scripts path, Pyrofork guard, and optional tgcrypto
from Extractor.core import compat  # noqa: F401
from Extractor.core.compat import USING_NATIVE_PYROFORK_LISTEN, ensure_event_loop

if not USING_NATIVE_PYROFORK_LISTEN:
    try:
        import pyromod  # noqa: F401
        from pyromod import listen  # noqa: F401
    except Exception:
        listen = None
else:
    listen = None

from collections import defaultdict
from pyrogram import Client
import config
from config import API_HASH, API_ID, BOT_TOKEN


def _patch_pyromod_listeners(client) -> None:
    """Safely normalize client.listeners when external pyromod is active (no-op on native Pyrofork)."""
    if USING_NATIVE_PYROFORK_LISTEN:
        return
    existing = getattr(client, "listeners", None)
    listeners = defaultdict(list)
    if isinstance(existing, dict):
        for k, v in existing.items():
            listeners[k] = list(v) if isinstance(v, (list, tuple)) else []

    for mod_path in ("pyromod.types", "pyromod.listen", "pyrogram.enums"):
        try:
            mod = __import__(mod_path, fromlist=["ListenerTypes"])
            lt_enum = getattr(mod, "ListenerTypes", None)
            if lt_enum is not None:
                for member in lt_enum:
                    listeners.setdefault(member, [])
        except Exception:
            continue

    client.listeners = listeners


_stream_handler = logging.StreamHandler(sys.stderr)
_stream_handler.setLevel(logging.INFO)
_file_handler = RotatingFileHandler("log.txt", maxBytes=5_000_000, backupCount=5)
_file_handler.setLevel(logging.INFO)

logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)5s/%(asctime)s] %(name)s: %(message)s",
    datefmt="%d-%b-%y %H:%M:%S",
    handlers=[_file_handler, _stream_handler],
    force=True,
)

LOGGER = logging.getLogger("Extractor")

BOT_ID = 0
BOT_NAME = ""
BOT_USERNAME = ""

os.makedirs("sessions", exist_ok=True)

_SESSION_NAMES = {
    "all": "sessions/AllInOneExtractor",
    "extractor": "sessions/TxtExtractorOnly",
    "uploader": "sessions/TxtUploaderOnly",
}
_session_name = _SESSION_NAMES.get(getattr(config, "BOT_MODE", "all"), "sessions/AllInOneExtractor")

app = Client(
    name=_session_name,
    api_id=API_ID or 1,
    api_hash=API_HASH or "placeholder",
    bot_token=BOT_TOKEN or "0:placeholder",
    sleep_threshold=120,
    workers=100,
)
_patch_pyromod_listeners(app)


async def info_bot() -> None:
    """Start the Pyrogram client and populate bot metadata."""
    global BOT_ID, BOT_NAME, BOT_USERNAME
    if not API_ID or not API_HASH or not BOT_TOKEN:
        raise RuntimeError(
            "Missing API_ID, API_HASH, or BOT_TOKEN. Configure them in .env or environment variables."
        )
    _patch_pyromod_listeners(app)
    if not getattr(app, "is_connected", False):
        await app.start()
    _patch_pyromod_listeners(app)
    getme = await app.get_me()
    BOT_ID = getme.id
    BOT_USERNAME = getme.username or ""
    BOT_NAME = f"{getme.first_name} {getme.last_name}".strip() if getme.last_name else getme.first_name
    LOGGER.info("Bot started as @%s (%s)", BOT_USERNAME, BOT_ID)


def _log_asyncio_exception(_loop, context) -> None:
    exc = context.get("exception")
    msg = context.get("message", "Unhandled asyncio exception")
    if exc is not None:
        LOGGER.error("%s: %s", msg, exc, exc_info=(type(exc), exc, exc.__traceback__))
    else:
        LOGGER.error("%s: %s", msg, context)


loop = ensure_event_loop()
loop.set_exception_handler(_log_asyncio_exception)
