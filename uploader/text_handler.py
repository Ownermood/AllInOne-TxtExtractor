import os
import re
import requests
import subprocess
from pyrogram import Client, filters
from pyrogram.types import Message


def _sanitize_txt_name(raw: str, default: str = "txt_file") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (raw or "").strip()).strip("._ ")
    return (cleaned or default)[:80]


async def text_to_txt(bot: Client, message: Message):
    editable = await message.reply_text(
        "<blockquote><b>Welcome to the Text to .txt Converter!\nSend the text to convert into a `.txt` file.</b></blockquote>"
    )
    input_message: Message = await bot.listen(message.chat.id, timeout=120)
    if not input_message.text:
        await message.reply_text("**Send valid text data**")
        return

    text_data = input_message.text.strip()
    try:
        await input_message.delete()
    except Exception:
        pass

    await editable.edit("**🔄 Send file name or send `/d` for default filename**")
    inputn: Message = await bot.listen(message.chat.id, timeout=120)
    raw_textn = (inputn.text or "/d").strip()
    try:
        await inputn.delete()
    except Exception:
        pass
    try:
        await editable.delete()
    except Exception:
        pass

    custom_file_name = "txt_file" if raw_textn == "/d" else _sanitize_txt_name(raw_textn)
    txt_file = os.path.join("downloads", f"{custom_file_name}.txt")
    os.makedirs(os.path.dirname(txt_file), exist_ok=True)
    try:
        with open(txt_file, "w", encoding="utf-8") as f:
            f.write(text_data)
        await message.reply_document(
            document=txt_file,
            caption=f"`{custom_file_name}.txt`\n\n<blockquote>You can now download your content! 📥</blockquote>",
        )
    finally:
        if os.path.exists(txt_file):
            try:
                os.remove(txt_file)
            except OSError:
                pass
