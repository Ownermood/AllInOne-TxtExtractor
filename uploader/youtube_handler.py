import os
import re
import shutil
import requests
import subprocess
import asyncio
import logging
import yt_dlp
try:
    from pyromod import listen  # noqa: F401
except Exception:
    listen = None
from pyrogram import Client
from pyrogram.types import Message
from pyrogram.errors import FloodWait
from vars import CREDIT, cookies_file_path
import globals

LOGGER = logging.getLogger("Uploader.youtube")


def _safe_filename(raw: str, default: str = "youtube_playlist") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (raw or "").strip()).strip("._ ")
    return (cleaned or default)[:80]


def _normalize_yt_entry_url(raw_url: str) -> str:
    u = (raw_url or "").strip()
    if not u:
        return ""
    if u.startswith(("http://", "https://")):
        return u
    return f"https://www.youtube.com/watch?v={u}"


#==============================================================================================================================

async def cookies_handler(client: Client, m: Message):
    editable = await m.reply_text(
        "**Please upload the YouTube Cookies file (.txt format).**",
        quote=True
    )

    downloaded_path = None
    try:
        input_message: Message = await client.listen(m.chat.id, timeout=120)

        if not input_message.document or not (input_message.document.file_name or "").lower().endswith(".txt"):
            await m.reply_text("Invalid file type. Please upload a .txt file.")
            return

        downloaded_path = await input_message.download()

        with open(downloaded_path, "r", encoding="utf-8", errors="ignore") as uploaded_file:
            cookies_content = uploaded_file.read()

        with open(cookies_file_path, "w", encoding="utf-8") as target_file:
            target_file.write(cookies_content)

        try:
            await editable.delete()
            await input_message.delete()
        except Exception:
            pass
        await m.reply_text(
            "✅ Cookies updated successfully.\n📂 Saved in `youtube_cookies.txt`."
        )

    except Exception as e:
        LOGGER.exception("cookies_handler error: %s", e)
        await m.reply_text(f"__**Failed Reason**__\n<blockquote>{str(e)}</blockquote>")
    finally:
        if downloaded_path and os.path.exists(downloaded_path) and os.path.abspath(downloaded_path) != os.path.abspath(cookies_file_path):
            try:
                os.remove(downloaded_path)
            except OSError:
                pass


#==============================================================================================================================
async def getcookies_handler(client: Client, m: Message):
    try:
        if not cookies_file_path or not os.path.isfile(cookies_file_path) or os.path.getsize(cookies_file_path) == 0:
            await m.reply_text("ℹ️ No `youtube_cookies.txt` file saved yet. Use `/cookies` to upload one.")
            return
        await client.send_document(
            chat_id=m.chat.id,
            document=cookies_file_path,
            caption="Here is the `youtube_cookies.txt` file."
        )
    except Exception as e:
        LOGGER.exception("getcookies_handler error: %s", e)
        await m.reply_text(f"⚠️ An error occurred: {str(e)}")


#==========================================================================================================================================================================================
async def ytm_handler(bot: Client, m: Message):
    globals.processing_request = True
    globals.cancel_requested = False
    completed_cleanly = False
    editable = await m.reply_text("**Input Type**\n\n<blockquote><b>01 •Send me the .txt file containing YouTube links\n02 •Send Single link or Set of YouTube multiple links</b></blockquote>")
    try:
        input_msg: Message = await bot.listen(editable.chat.id, timeout=120)
    except Exception:
        globals.processing_request = False
        await editable.edit("⏱️ Timeout! Please run `/ytm` again.")
        return

    if input_msg.document and (input_msg.document.file_name or "").lower().endswith(".txt"):
        x = await input_msg.download()
        file_name, _ext = os.path.splitext(os.path.basename(x))
        playlist_name = file_name.replace('_', ' ')
        try:
            with open(x, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            links = [i.split("://", 1) for i in content.split("\n") if "://" in i]
        except Exception:
            await m.reply_text("**Invalid file input.**")
            globals.processing_request = False
            return
        finally:
            if os.path.exists(x):
                try:
                    os.remove(x)
                except OSError:
                    pass

        if not links:
            await editable.edit("**No YouTube URLs found in the uploaded `.txt` file.**")
            globals.processing_request = False
            return

        await editable.edit(f"**• Total 🔗 Links Found: `{len(links)}`\n• Send starting index (default `1`):**")
        try:
            input0: Message = await bot.listen(editable.chat.id, timeout=20)
            raw_text = (input0.text or "1").strip()
            await input0.delete(True)
        except Exception:
            raw_text = '1'

        try:
            await editable.delete()
        except Exception:
            pass
        try:
            arg = max(1, min(int(raw_text), len(links)))
        except ValueError:
            arg = 1
        count = arg
        try:
            if arg == 1:
                playlist_message = await m.reply_text(f"<blockquote><b>⏯️Playlist : {playlist_name}</b></blockquote>")
                await bot.pin_chat_message(m.chat.id, playlist_message.id)
        except Exception:
            pass

    elif input_msg.text:
        links = [i.split("://", 1) for i in input_msg.text.strip().split("\n") if "://" in i]
        if not links:
            await editable.edit("**No valid YouTube URLs found.**")
            globals.processing_request = False
            return
        count = 1
        arg = 1
        try:
            await editable.delete()
            await input_msg.delete(True)
        except Exception:
            pass
    else:
        await m.reply_text("**Invalid input. Send either a .txt file or YouTube links.**")
        globals.processing_request = False
        return

    try:
        ck_arg = f'--cookies "{cookies_file_path}"' if cookies_file_path and os.path.isfile(cookies_file_path) and os.path.getsize(cookies_file_path) > 0 else ""
        aria_arg = '--external-downloader aria2c --downloader-args "aria2c: -x 16 -j 16 -k 1M -s 16"' if shutil.which("aria2c") else ""
        for i in range(arg - 1, len(links)):
            if globals.cancel_requested:
                await m.reply_text("🚦**STOPPED**🚦")
                globals.cancel_requested = False
                return
            Vxy = links[i][1].replace("www.youtube-nocookie.com/embed/", "youtu.be/").replace("www.youtube.com/embed/", "youtu.be/").replace("youtube.com/embed/", "youtu.be/")
            url = "https://" + Vxy
            audio_title = "YouTube Audio"
            try:
                oembed_url = f"https://www.youtube.com/oembed?url={url}&format=json"
                response = await asyncio.to_thread(requests.get, oembed_url, timeout=10)
                if response.status_code == 200:
                    audio_title = response.json().get('title', 'YouTube Audio')
            except Exception:
                pass
            audio_title = re.sub(r'[\\/:*?"<>|\'`$;\r\n]+', " ", audio_title).strip() or "YouTube Audio"
            name = _safe_filename(f'{audio_title[:60]} {CREDIT}', default=f"yt_audio_{count}")
            name1 = f'{audio_title} {CREDIT}'.strip()

            if "youtube.com" in url or "youtu.be" in url:
                prog = await m.reply_text(f"<i><b>Audio Downloading</b></i>\n<blockquote><b>{str(count).zfill(3)}) {name1}</b></blockquote>")
                cmd = f'yt-dlp -x --audio-format mp3 {ck_arg} --concurrent-fragments 16 "{url}" -o "{name}.%(ext)s" {aria_arg}'
                LOGGER.info("Running ytm cmd: %s", cmd)
                proc = await asyncio.create_subprocess_shell(cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                _, err_b = await proc.communicate()
                if not os.path.exists(f'{name}.mp3') and aria_arg:
                    cmd_fb = f'yt-dlp -x --audio-format mp3 {ck_arg} --concurrent-fragments 16 "{url}" -o "{name}.%(ext)s"'
                    proc = await asyncio.create_subprocess_shell(cmd_fb, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                    _, err_b = await proc.communicate()
                try:
                    await prog.delete(True)
                except Exception:
                    pass
                if os.path.exists(f'{name}.mp3'):
                    try:
                        await bot.send_document(
                            chat_id=m.chat.id,
                            document=f'{name}.mp3',
                            caption=f'**🎵 Title : **[{str(count).zfill(3)}] - {name1}.mp3\n\n🔗**Video link** : {url}\n\n🌟** Extracted By **: {CREDIT}',
                        )
                    except Exception as e:
                        LOGGER.exception("Failed sending mp3 %s: %s", name, e)
                        await m.reply_text(f'⚠️**Upload Failed**⚠️\n**Name** =>> `{str(count).zfill(3)} {name1}`\n**Reason** =>> `{e}`', disable_web_page_preview=True)
                    finally:
                        if os.path.exists(f'{name}.mp3'):
                            try:
                                os.remove(f'{name}.mp3')
                            except OSError:
                                pass
                    count += 1
                else:
                    err_tail = (err_b.decode(errors="ignore").strip().splitlines() or ["Download failed"])[-1][:180]
                    LOGGER.error("ytm download failed for %s: %s", url, err_tail)
                    await m.reply_text(f'⚠️**Downloading Failed**⚠️\n**Name** =>> `{str(count).zfill(3)} {name1}`\n**Reason** =>> `{err_tail}`', disable_web_page_preview=True)
                    count += 1

        completed_cleanly = True
    except Exception as e:
        LOGGER.exception("ytm_handler error: %s", e)
        await m.reply_text(f"<b>Failed Reason:</b>\n<blockquote><b>{str(e)}</b></blockquote>")
    finally:
        globals.processing_request = False
        if completed_cleanly:
            await m.reply_text("<blockquote><b>✅ All YouTube Music Downloads Finished</b></blockquote>")


#========================================================================================================================================================================================================
async def y2t_handler(bot: Client, message: Message):
    editable = await message.reply_text(
        "<blockquote><b>Send YouTube Video/Playlist link to convert into a `.txt` file</b></blockquote>"
    )

    try:
        input_message: Message = await bot.listen(message.chat.id, timeout=120)
    except Exception:
        await editable.edit("⏱️ Timeout! Please run `/y2t` again.")
        return

    youtube_link = (input_message.text or "").strip()
    try:
        await input_message.delete(True)
    except Exception:
        pass

    if not youtube_link.startswith(("http://", "https://")):
        await editable.edit("❌ Please send a valid YouTube video or playlist URL.")
        return

    await editable.edit("🔄 **Fetching YouTube playlist/video links...**")

    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': True,
        'skip_download': True,
    }
    if cookies_file_path and os.path.isfile(cookies_file_path) and os.path.getsize(cookies_file_path) > 0:
        ydl_opts['cookiefile'] = cookies_file_path

    def _extract():
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            return ydl.extract_info(youtube_link, download=False)

    try:
        result = await asyncio.to_thread(_extract)
    except Exception as e:
        LOGGER.exception("y2t_handler yt-dlp error: %s", e)
        await editable.edit(f"❌ **YouTube Extract Failed:**\n<blockquote>{str(e)[:400]}</blockquote>")
        return

    if not result:
        await editable.edit("❌ No videos found for this YouTube link.")
        return

    title = result.get('title') or ('youtube_playlist' if 'entries' in result else 'youtube_video')
    safe_title = _safe_filename(title, default="youtube_links")

    videos = []
    if 'entries' in result and result['entries']:
        for entry in result['entries']:
            if not entry:
                continue
            video_title = (entry.get('title') or 'Untitled').replace(":", " ").replace("\n", " ").strip()
            url = _normalize_yt_entry_url(entry.get('webpage_url') or entry.get('url') or entry.get('id') or '')
            if url:
                videos.append(f"{video_title}:{url}")
    else:
        video_title = (result.get('title') or 'Untitled').replace(":", " ").replace("\n", " ").strip()
        url = _normalize_yt_entry_url(result.get('webpage_url') or result.get('url') or youtube_link)
        if url:
            videos.append(f"{video_title}:{url}")

    if not videos:
        await editable.edit("❌ No playable video URLs found.")
        return

    txt_file = os.path.join("downloads", f"{safe_title}.txt")
    os.makedirs(os.path.dirname(txt_file), exist_ok=True)
    try:
        with open(txt_file, 'w', encoding='utf-8') as f:
            f.write('\n'.join(videos))

        try:
            await editable.delete()
        except Exception:
            pass
        await message.reply_document(
            document=txt_file,
            caption=f'<a href="{youtube_link}">__**Click Here to Open Link**__</a>\n<blockquote>{safe_title}.txt ({len(videos)} links)</blockquote>\n',
        )
    finally:
        if os.path.exists(txt_file):
            try:
                os.remove(txt_file)
            except OSError:
                pass
    
