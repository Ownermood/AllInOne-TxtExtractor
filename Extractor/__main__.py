"""Entry point for `python -m Extractor`."""

import asyncio
import importlib
import logging
import os
import signal

from Extractor.core.compat import ensure_event_loop  # noqa: F401
from pyrogram import idle

import config
from Extractor import LOGGER, app, info_bot
from Extractor.modules import ALL_MODULES


_SHARED_MODULES = {
    "start",
    "stats",
    "plans",
    "broadcast",
    "check",
    "eval",
    "utils_cmd",
    "forward",
}
_UPLOADER_MODULES = {"uploader_hub"}


def get_modules_for_mode(mode: str | None = None) -> list[str]:
    """Return the module list enabled for the active BOT_MODE ('all', 'extractor', 'uploader')."""
    active = (mode or getattr(config, "BOT_MODE", "all") or "all").strip().lower()
    if active == "extractor":
        return [m for m in ALL_MODULES if m not in _UPLOADER_MODULES]
    if active == "uploader":
        return [m for m in ALL_MODULES if m in _SHARED_MODULES or m in _UPLOADER_MODULES]
    return list(ALL_MODULES)


def load_all_modules(mode: str | None = None) -> list[str]:
    """Import enabled plugin modules inside Extractor.modules for the active BOT_MODE."""
    target_modules = get_modules_for_mode(mode)
    loaded: list[str] = []
    for module_name in target_modules:
        try:
            importlib.import_module(f"Extractor.modules.{module_name}")
            loaded.append(module_name)
        except Exception as exc:
            LOGGER.exception("Failed to load module '%s': %s", module_name, exc)
    LOGGER.info(
        "[mode=%s] Loaded %d/%d modules: %s",
        (mode or config.BOT_MODE),
        len(loaded),
        len(target_modules),
        ", ".join(loaded),
    )
    return loaded


async def boot_bot() -> None:
    """Start keep-alive (if enabled), load all modules, start Pyrogram client, and idle."""
    if config.ENABLE_KEEP_ALIVE:
        try:
            from keep_alive import keep_alive
            keep_alive()
        except Exception as exc:
            LOGGER.warning("Keep-alive server skipped: %s", exc)

    load_all_modules()
    await info_bot()

    # Start periodic temp-file cleanup task from uploader_hub when uploader is active
    cleanup_task = None
    if config.BOT_MODE in ("all", "uploader"):
        try:
            from Extractor.modules.uploader_hub import auto_cleanup_loop
            cleanup_task = asyncio.create_task(auto_cleanup_loop())
        except Exception as exc:
            LOGGER.warning("Auto-cleanup loop skipped: %s", exc)

    LOGGER.info("» Bot deployed successfully in '%s' mode! Waiting for updates...", config.BOT_MODE)
    await idle()
    LOGGER.info("» Stopping bot...")
    if cleanup_task:
        cleanup_task.cancel()
    if getattr(app, "is_connected", False):
        try:
            await asyncio.wait_for(app.stop(), timeout=4.0)
        except Exception:
            pass


def run() -> None:
    """Run the bot safely on Python 3.10 through 3.14+ with clean Ctrl+C exit."""
    loop = ensure_event_loop()
    stop_hits = {"count": 0}

    def _handle_stop(signum, _frame):
        stop_hits["count"] += 1
        if stop_hits["count"] >= 2:
            LOGGER.info("Force exiting immediately...")
            os._exit(0)
        LOGGER.info("Received signal %s, shutting down...", signum)
        for task in asyncio.all_tasks(loop):
            task.cancel()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_stop)
        except (ValueError, OSError):
            pass

    try:
        loop.run_until_complete(boot_bot())
    except (KeyboardInterrupt, asyncio.CancelledError):
        LOGGER.info("Bot interrupted by user.")
    finally:
        pending = asyncio.all_tasks(loop)
        for task in pending:
            task.cancel()
        if pending:
            try:
                loop.run_until_complete(
                    asyncio.wait_for(asyncio.gather(*pending, return_exceptions=True), timeout=2.0)
                )
            except Exception:
                pass
        if not loop.is_closed():
            loop.close()
        LOGGER.info("» Bot stopped cleanly. Goodbye!")
        os._exit(0)


if __name__ == "__main__":
    run()
