"""Extractor package initialization — Python 3.14 & Termux compatible."""

import logging
import os
from logging.handlers import RotatingFileHandler

# Apply Python 3.14 event loop fix, ~/scripts path, and optional tgcrypto before Pyrogram import
from Extractor.core import compat  # noqa: F401
from Extractor.core.compat import ensure_event_loop

try:
    import pyromod  # noqa: F401
    from pyromod import listen  # noqa: F401
except Exception:
    listen = None

from pyrogram import Client
from config import API_HASH, API_ID, BOT_TOKEN

logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)5s/%(asctime)s] %(name)s: %(message)s",
    datefmt="%d-%b-%y %H:%M:%S",
    handlers=[
        RotatingFileHandler("log.txt", maxBytes=5_000_000, backupCount=5),
        logging.StreamHandler(),
    ],
)

LOGGER = logging.getLogger("Extractor")

BOT_ID = 0
BOT_NAME = ""
BOT_USERNAME = ""

os.makedirs("sessions", exist_ok=True)

app = Client(
    name="sessions/AllInOneExtractor",
    api_id=API_ID or 1,
    api_hash=API_HASH or "placeholder",
    bot_token=BOT_TOKEN or "0:placeholder",
    sleep_threshold=120,
    workers=100,
)


async def info_bot() -> None:
    """Start the Pyrogram client and populate bot metadata."""
    global BOT_ID, BOT_NAME, BOT_USERNAME
    if not API_ID or not API_HASH or not BOT_TOKEN:
        raise RuntimeError(
            "Missing API_ID, API_HASH, or BOT_TOKEN. Configure them in .env or environment variables."
        )
    if not getattr(app, "is_connected", False):
        await app.start()
    getme = await app.get_me()
    BOT_ID = getme.id
    BOT_USERNAME = getme.username or ""
    BOT_NAME = f"{getme.first_name} {getme.last_name}".strip() if getme.last_name else getme.first_name
    LOGGER.info("Bot started as @%s (%s)", BOT_USERNAME, BOT_ID)


loop = ensure_event_loop()
