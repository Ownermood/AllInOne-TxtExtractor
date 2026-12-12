"""/e2t — TXT file sorter / cleaner.

Upload a `.txt` batch and the bot returns a clean copy with its lines
grouped by the `(Subject)` prefix of the title (subjects A–Z, titles A–Z
inside each; lines with no subject come last). Every line is kept
byte-for-byte, so any `*key` on an m3u8 line or `[Pass: ...]` on a PDF
line stays exactly as it was. Only blank lines are dropped; nothing else
is changed, added or removed.

Written fresh for AllInOne — not copied from any third-party bot.
"""

import asyncio
import os

from pyrogram import filters
from pyrogram.types import Message

from Extractor import app
from Extractor.core import ux

# Suppress the uploader's auto-.txt handler while this interactive flow runs,
# so the uploaded file reaches app.listen instead of the DRM uploader.
try:
    from Extractor.modules.uploader_hub import _active_interactive_chats
except Exception:  # pragma: no cover - uploader always loads in practice
    _active_interactive_chats = set()

_TIMEOUT = 300
_DL_DIR = "downloads"


def _title_of(line: str) -> str:
    """The title part before the first ':' in `Title:URL`, lowercased."""
    return line.split(":", 1)[0].strip().lower()


def _subject_of(line: str) -> str:
    """The `(Subject)` prefix of the title, lowercased; '' if the line has none."""
    title = line.split(":", 1)[0].strip()
    if title.startswith("("):
        end = title.find(")")
        if end != -1:
            return title[1:end].strip().lower()
    return ""


def _sort_txt_lines(raw_lines):
    """Drop blank lines, keep every other line byte-exact, group by subject.

    Lines are grouped by their `(Subject)` prefix with subjects ordered A–Z,
    and titles ordered A–Z inside each subject. Lines with no `(Subject)`
    prefix come last. `sorted` is stable, so lines sharing a key keep their
    original order and `*key` / `[Pass: ...]` suffixes are never touched.
    """
    lines = [ln.rstrip("\n").rstrip("\r") for ln in raw_lines]
    lines = [ln for ln in lines if ln.strip()]
    # "￿" pushes subject-less lines to the end while keeping named
    # subjects in A–Z order; the title is the secondary (within-group) key.
    return sorted(lines, key=lambda ln: (_subject_of(ln) or "￿", _title_of(ln)))


async def e2t_flow(client, message: Message):
    """Shared core for the /e2t command and the Tools-menu button."""
    chat_id = message.chat.id
    _active_interactive_chats.add(chat_id)
    try:
        await message.reply_text(
            ux.card(
                "✏️ SORT / CLEAN TXT",
                "Send me a `.txt` file and I'll group its links by subject "
                "(A–Z), sort titles A–Z inside each, and return a clean copy.\n"
                "Every link, `*key` and `[Pass: ...]` stays exactly as it is.\n\n"
                "Type /cancel to stop.",
            )
        )

        try:
            doc_msg: Message = await app.listen(chat_id, timeout=_TIMEOUT)
        except asyncio.TimeoutError:
            await message.reply_text(ux.fail("Timed out — send /e2t again when you're ready."))
            return

        if doc_msg.text and doc_msg.text.strip().lower() in ("/cancel", "cancel"):
            await message.reply_text(ux.info("Cancelled."))
            return
        if not doc_msg.document or not (doc_msg.document.file_name or "").lower().endswith(".txt"):
            await message.reply_text(ux.fail("That's not a `.txt` file. Send /e2t again."))
            return

        src_name = doc_msg.document.file_name or "batch.txt"

        await message.reply_text(
            ux.card(
                "📝 OUTPUT NAME",
                "Send a name for the cleaned file, or type `d` to keep the original name.",
            )
        )

        try:
            name_msg: Message = await app.listen(chat_id, timeout=_TIMEOUT)
        except asyncio.TimeoutError:
            await message.reply_text(ux.fail("Timed out — send /e2t again when you're ready."))
            return

        choice = (name_msg.text or "").strip()
        if choice.lower() in ("/cancel", "cancel"):
            await message.reply_text(ux.info("Cancelled."))
            return
        label = os.path.splitext(src_name)[0] if (not choice or choice.lower() == "d") else choice

        os.makedirs(_DL_DIR, exist_ok=True)
        in_path = os.path.join(_DL_DIR, f"e2t_in_{chat_id}.txt")
        out_path = ""
        try:
            await doc_msg.download(in_path)

            try:
                with open(in_path, "r", encoding="utf-8", errors="ignore") as f:
                    raw_lines = f.readlines()
            except Exception:
                await message.reply_text(ux.fail("Couldn't read that file — please try again."))
                return

            sorted_lines = _sort_txt_lines(raw_lines)
            if not sorted_lines:
                await message.reply_text(ux.fail("That file had no usable lines."))
                return

            out_name = ux.fname("CLAT OWNER", label)
            out_path = os.path.join(_DL_DIR, out_name)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write("\n".join(sorted_lines) + "\n")

            await message.reply_document(
                document=out_path,
                caption=ux.card(
                    "✅ TXT SORTED",
                    f"{len(sorted_lines)} links, grouped by subject (A–Z).\n{ux.credit_link()}",
                ),
            )
        finally:
            for p in (in_path, out_path):
                if p:
                    try:
                        os.remove(p)
                    except OSError:
                        pass
    finally:
        _active_interactive_chats.discard(chat_id)


@app.on_message(filters.command(["e2t"]))
async def e2t_command(client, message: Message):
    await e2t_flow(client, message)
