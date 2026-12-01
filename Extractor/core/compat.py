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


# Ensure a default event loop exists at import time for Pyrogram / Pyrofork on Python 3.14
ensure_event_loop()


def install_pyrofork_pyromod_guard() -> bool:
    """Prevent external `pyromod` from double-patching Pyrofork's native listen/ask engine.

    Pyrofork 2.3.x includes native `Client.listen()` and `Client.ask()` support.
    Importing external `pyromod` on top of Pyrofork double-wraps `MessageHandler`,
    causing `KeyError: <ListenerTypes.MESSAGE>` and `RecursionError` on every update.
    Returns True if Pyrofork native listen was detected and guarded.
    """
    try:
        import types
        from pyrogram import Client as _PyroClient

        if hasattr(_PyroClient, "listen"):
            if "pyromod" not in sys.modules:
                shim = types.ModuleType("pyromod")
                listen_shim = types.ModuleType("pyromod.listen")
                shim.listen = listen_shim
                sys.modules["pyromod"] = shim
                sys.modules["pyromod.listen"] = listen_shim
            return True
    except Exception:
        pass
    return False


USING_NATIVE_PYROFORK_LISTEN = install_pyrofork_pyromod_guard()


def install_safe_callback_answer() -> None:
    """Wrap CallbackQuery.answer globally so expired QUERY_ID_INVALID after mobile reconnects never crashes handlers."""
    try:
        from pyrogram.types import CallbackQuery

        orig_answer = getattr(CallbackQuery, "answer", None)
        if orig_answer is None or getattr(orig_answer, "_safe_wrapped", False):
            return

        async def _safe_cb_answer(self, *args, **kwargs):
            try:
                return await orig_answer(self, *args, **kwargs)
            except Exception as exc:
                if "QUERY_ID_INVALID" in str(exc) or exc.__class__.__name__ == "QueryIdInvalid":
                    return None
                raise

        _safe_cb_answer._safe_wrapped = True
        CallbackQuery.answer = _safe_cb_answer
    except Exception:
        pass


install_safe_callback_answer()


def install_safe_log_channel_guard() -> None:
    """Safely no-op send_* calls when chat_id is 0/empty (optional log channels disabled)."""
    try:
        from pyrogram import Client as _PyroClient

        for method_name in (
            "send_message",
            "send_document",
            "send_photo",
            "send_video",
            "copy_message",
            "forward_messages",
        ):
            orig = getattr(_PyroClient, method_name, None)
            if orig is None or getattr(orig, "_safe_chat_wrapped", False):
                continue

            def _make_wrapper(fn):
                async def _wrapped(self, *args, **kwargs):
                    cid = args[0] if args else kwargs.get("chat_id")
                    if cid in (0, "0", None, ""):
                        return None
                    try:
                        return await fn(self, *args, **kwargs)
                    except Exception as exc:
                        err_txt = str(exc).upper()
                        if any(
                            code in err_txt
                            for code in (
                                "CHANNEL_INVALID",
                                "PEER_ID_INVALID",
                                "CHANNEL_PRIVATE",
                                "CHAT_WRITE_FORBIDDEN",
                                "USER_BANNED_IN_CHANNEL",
                            )
                        ):
                            try:
                                import config as _cfg
                                log_ids = {
                                    getattr(_cfg, k, 0)
                                    for k in ("PREMIUM_LOGS", "CHANNEL_ID", "CHANNEL_ID2", "LOG_GROUP")
                                }
                                log_ids.discard(0)
                                if cid in log_ids or str(cid) in {str(x) for x in log_ids}:
                                    import logging as _logging
                                    _logging.getLogger("Extractor.compat").warning(
                                        "Skipping unreachable log channel %s: %s", cid, exc
                                    )
                                    return None
                            except Exception:
                                pass
                        raise

                _wrapped._safe_chat_wrapped = True
                return _wrapped

            setattr(_PyroClient, method_name, _make_wrapper(orig))
    except Exception:
        pass


install_safe_log_channel_guard()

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
