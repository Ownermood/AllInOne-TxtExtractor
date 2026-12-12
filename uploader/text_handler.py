import os
import re
import asyncio
from pyrogram import Client
from pyrogram.types import Message


def _sanitize_txt_name(raw: str, default: str = "txt_file") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (raw or "").strip()).strip("._ ")
    return (cleaned or default)[:80]


async def text_to_txt(bot: Client, message: Message):
    user_id = str(message.from_user.id)
    # Inform the user to send the text data and its desired file name
    editable = await message.reply_text(f"<blockquote><b>Welcome to the Text to .txt Converter!\nSend the **text** for convert into a `.txt` file.</b></blockquote>")
    try:
        input_message: Message = await bot.listen(message.chat.id, timeout=180)
    except asyncio.TimeoutError:
        await editable.edit_text("⌛ Nothing received. Send /t2t again when ready.")
        return
    if not input_message.text:
        await message.reply_text("**Send valid text data**")
        return

    text_data = input_message.text.strip()
    await input_message.delete()  # Corrected here
    
    await editable.edit("**🔄 Send file name or send /d for filename**")
    try:
        inputn: Message = await bot.listen(message.chat.id, timeout=120)
        raw_textn = (inputn.text or "/d").strip()
        await inputn.delete()
    except asyncio.TimeoutError:
        raw_textn = '/d'
    await editable.delete()

    # Only a plain file name: "../" or "/" could overwrite or delete bot files.
    if raw_textn == '/d':
        custom_file_name = 'txt_file'
    else:
        custom_file_name = _sanitize_txt_name(raw_textn)

    txt_file = os.path.join("downloads", f'{custom_file_name}.txt')
    os.makedirs(os.path.dirname(txt_file), exist_ok=True)  # Ensure the directory exists
    with open(txt_file, 'w', encoding='utf-8') as f:
        f.write(text_data)
        
    await message.reply_document(document=txt_file, caption=f"`{custom_file_name}.txt`\n\n<blockquote>You can now download your content! 📥</blockquote>")
    os.remove(txt_file)

# Define paths for uploaded file and processed file
UPLOAD_FOLDER = '/path/to/upload/folder'
EDITED_FILE_PATH = '/path/to/save/edited_output.txt'
