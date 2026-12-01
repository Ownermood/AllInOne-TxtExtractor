"""Per-session runtime settings for the TXT-to-Video/PDF DRM uploader."""

import asyncio
import os

from vars import CREDIT, CREDIT_LINK, OWNER  # noqa: F401

# Processing state
processing_request = False
cancel_requested = False

# Concurrency semaphore (max 3 parallel downloads)
download_semaphore = asyncio.Semaphore(3)

# User settings (per session — configurable live via /settings UI)
caption = "/cc1"
endfilename = "/d"
thumb = "/d"
CR = f"{CREDIT}"
CR_LINK = f"{CREDIT_LINK}"
cwtoken = os.environ.get("CW_TOKEN", "").strip()
cptoken = os.environ.get("CP_TOKEN", "cptoken").strip() or "cptoken"
pwtoken = os.environ.get("PW_TOKEN", "pwtoken").strip() or "pwtoken"
vidwatermark = "/d"
raw_text2 = "480"
quality = "480p"
res = "854x480"
topic = "/yes"

# Auto-cleanup threshold (delete temp files older than X seconds)
CLEANUP_AGE_SECONDS = 3600
