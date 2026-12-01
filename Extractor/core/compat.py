"""Compatibility layer for Python 3.14, Termux, optional tgcrypto, and ~/scripts helpers."""

import asyncio
import os
import re
import sys
from typing import Dict, List

# 1. Inject ~/scripts and project uploader/ into sys.path
_SCRIPTS_DIR = os.path.expanduser("~/scripts")
if os.path.isdir(_SCRIPTS_DIR) and _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

_UPLOADER_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "uploader"))
if os.path.isdir(_UPLOADER_DIR) and _UPLOADER_DIR not in sys.path:
    sys.path.append(_UPLOADER_DIR)

# 2. Load external bot_loop_fix if available; otherwise apply built-in Python 3.14 loop fix
try:
    import bot_loop_fix  # noqa: F401
except ImportError:
    bot_loop_fix = None


_DEFAULT_LOOP = None


def ensure_event_loop() -> asyncio.AbstractEventLoop:
    """Return an active event loop safely on Python 3.10 through 3.14+ without DeprecationWarning."""
    global _DEFAULT_LOOP
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        pass

    if _DEFAULT_LOOP is not None and not _DEFAULT_LOOP.is_closed():
        return _DEFAULT_LOOP

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    _DEFAULT_LOOP = loop
    return loop


# Ensure a default event loop exists at import time for Pyrogram / Pyromod on Python 3.14
ensure_event_loop()

# 3. Optional tgcrypto fallback (avoids ModuleNotFoundError on Termux / Python 3.14)
try:
    import tgcrypto  # noqa: F401
except ImportError:
    tgcrypto = None

# 4. Optional bot_bridge integration with clean built-in fallbacks
try:
    from bot_bridge import extract_from_txt, sanitize_filename  # type: ignore
except ImportError:
    def sanitize_filename(name: str, default: str = "file", max_length: int = 80) -> str:
        """Sanitize strings into safe cross-platform filenames."""
        cleaned = re.sub(r'[\\/:*?"<>|\t\n\r]+', " ", str(name or "")).strip()
        cleaned = re.sub(r"\s+", "_", cleaned).strip("._ ")
        if not cleaned:
            cleaned = default
        return cleaned[:max_length]

    def extract_from_txt(txt_path: str) -> Dict[str, object]:
        """Parse a `Title:URL` .txt file and return categorized link counts."""
        pdfs: List[str] = []
        videos: List[str] = []
        others: List[str] = []

        if not txt_path or not os.path.exists(txt_path):
            return {"total": 0, "pdfs": pdfs, "videos": videos, "others": others}

        with open(txt_path, "r", encoding="utf-8", errors="ignore") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line:
                    continue
                lower = line.lower()
                if ".pdf" in lower:
                    pdfs.append(line)
                elif any(ext in lower for ext in (".m3u8", ".mp4", ".mpd", ".mkv", ".webm", "youtu.be", "youtube.com")):
                    videos.append(line)
                else:
                    others.append(line)

        return {
            "total": len(pdfs) + len(videos) + len(others),
            "pdfs": pdfs,
            "videos": videos,
            "others": others,
        }
