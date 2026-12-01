"""Download and upload helper utilities (with optional tgcrypto fallback)."""

import asyncio
import concurrent.futures
import datetime
import os
import subprocess
import time

import aiofiles
import aiohttp
import requests
from pyrogram import Client
from pyrogram.types import Message

from Extractor.core.compat import tgcrypto  # noqa: F401
from p_bar import progress_bar


def duration(filename):
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            filename,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    try:
        return float(result.stdout)
    except ValueError:
        return 0.0


def exec_cmd(cmd):
    process = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    output = process.stdout.decode(errors="ignore")
    print(output)
    return output


def pull_run(work, cmds):
    with concurrent.futures.ThreadPoolExecutor(max_workers=work) as executor:
        return list(executor.map(exec_cmd, cmds))


async def aio(url, name):
    k = f"{name}.pdf"
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            if resp.status == 200:
                async with aiofiles.open(k, mode="wb") as f:
                    await f.write(await resp.read())
    return k


async def download(url, name):
    return await aio(url, name)


def parse_vid_info(info):
    info = info.strip().split("\n")
    new_info = []
    temp = []
    for i in info:
        i = str(i)
        if "[" not in i and "---" not in i:
            while "  " in i:
                i = i.replace("  ", " ")
            parts = i.strip().split("|")[0].split(" ", 2)
            try:
                if "RESOLUTION" not in parts[2] and parts[2] not in temp and "audio" not in parts[2]:
                    temp.append(parts[2])
                    new_info.append((parts[0], parts[2]))
            except Exception:
                pass
    return new_info


def vid_info(info):
    info = info.strip().split("\n")
    new_info = {}
    temp = []
    for i in info:
        i = str(i)
        if "[" not in i and "---" not in i:
            while "  " in i:
                i = i.replace("  ", " ")
            parts = i.strip().split("|")[0].split(" ", 3)
            try:
                if "RESOLUTION" not in parts[2] and parts[2] not in temp and "audio" not in parts[2]:
                    temp.append(parts[2])
                    new_info[f"{parts[2]}"] = f"{parts[0]}"
            except Exception:
                pass
    return new_info


async def run(cmd):
    proc = await asyncio.create_subprocess_shell(
        cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 1:
        return False
    if stdout:
        return f"[stdout]\n{stdout.decode(errors='ignore')}"
    if stderr:
        return f"[stderr]\n{stderr.decode(errors='ignore')}"
    return ""


def old_download(url, file_name, chunk_size=1024 * 10):
    if os.path.exists(file_name):
        os.remove(file_name)
    r = requests.get(url, allow_redirects=True, stream=True, timeout=30)
    with open(file_name, "wb") as fd:
        for chunk in r.iter_content(chunk_size=chunk_size):
            if chunk:
                fd.write(chunk)
    return file_name


def human_readable_size(size, decimal_places=2):
    for unit in ["B", "KB", "MB", "GB", "TB", "PB"]:
        if size < 1024.0 or unit == "PB":
            break
        size /= 1024.0
    return f"{size:.{decimal_places}f} {unit}"


def time_name():
    date = datetime.date.today()
    now = datetime.datetime.now()
    current_time = now.strftime("%H%M%S")
    return f"{date} {current_time}.mp4"


async def download_video(url, cmd, name):
    download_cmd = f"{cmd} -R 25 --fragment-retries 25 --external-downloader aria2c --downloader-args 'aria2c: -x 16 -j 32'"
    os.system(download_cmd)
    if os.path.isfile(name):
        return name
    if os.path.isfile(f"{name}.webm"):
        return f"{name}.webm"
    base = os.path.splitext(name)[0]
    for ext in (".mkv", ".mp4", ".mp4.webm"):
        if os.path.isfile(f"{base}{ext}"):
            return f"{base}{ext}"
    return name


async def send_doc(bot: Client, m: Message, cc, ka, cc1, prog, count, name):
    reply = await m.reply_text(f"Uploading - `{name}`")
    await asyncio.sleep(1)
    await m.reply_document(ka, caption=cc1)
    await reply.delete()
    if os.path.exists(ka):
        os.remove(ka)
    await asyncio.sleep(1)


async def send_vid(bot: Client, m: Message, cc, filename, thumb, name, prog):
    subprocess.run(f'ffmpeg -y -i "{filename}" -ss 00:01:00 -vframes 1 "{filename}.jpg"', shell=True)
    await prog.delete()
    reply = await m.reply_text(f"**Uploading ...** - `{name}`")
    thumbnail = f"{filename}.jpg" if thumb == "no" else thumb
    dur = int(duration(filename))
    start_time = time.time()

    try:
        await m.reply_video(
            filename,
            caption=cc,
            supports_streaming=True,
            height=720,
            width=1280,
            thumb=thumbnail if thumbnail and os.path.exists(thumbnail) else None,
            duration=dur,
            progress=progress_bar,
            progress_args=(reply, start_time),
        )
    except Exception:
        await m.reply_document(
            filename,
            caption=cc,
            progress=progress_bar,
            progress_args=(reply, start_time),
        )
    if os.path.exists(filename):
        os.remove(filename)
    if os.path.exists(f"{filename}.jpg"):
        os.remove(f"{filename}.jpg")
    await reply.delete()
