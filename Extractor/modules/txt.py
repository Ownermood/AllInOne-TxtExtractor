"""Patched /txt extractor module (Ankit With Rojgar, The Last Exam, The Mission Institute).

Incorporates all merged patches:
- Safe ID*Password credential validation (`parse_login_credentials`)
- Institute header guard (returns early on unsupported hosts)
- Fixed topic fetch URL (`fetch_topics_response`, removing stray positional arg bug)
- Safe AES-128-CBC decryption + .txt generation + bot_bridge summary (`write_decrypted_txt_and_summarize`)
- Pyrogram v2 compatible filters (no `~filters.edited`) & optional `tgcrypto`
"""

from base64 import b64decode
import json
import os
import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from pyrogram import Client, filters
from pyrogram.types import Message

from Extractor import app
from Extractor.core.compat import extract_from_txt, sanitize_filename

SUPPORTED_INSTITUTES = {
    "lastexamapi.teachx.in": None,
    "missionapi.appx.co.in": "4",
    "rozgarapinew.teachx.in": "1",
}


def parse_login_credentials(raw_text: str):
    """Validate and split `ID*Password` safely (avoids IndexError when '*' is missing)."""
    if not raw_text or "*" not in raw_text:
        return None, None
    email, password = raw_text.split("*", 1)
    email, password = email.strip(), password.strip()
    if not email or not password:
        return None, None
    return email, password


def fetch_topics_response(ins: str, course_id: str, subject_id: str, headers: dict):
    """Fetch topics for a course/subject (fixes stray positional arg bug in requests.get)."""
    return requests.get(
        f"https://{ins}/get/alltopicfrmlivecourseclass?courseid={course_id}&subjectid={subject_id}",
        headers=headers,
        timeout=25,
    )


def write_decrypted_txt_and_summarize(
    ins: str, topic_name: str, topic_items: list, out_dir: str = "."
):
    """Safe AES-128-CBC decrypt + .txt generation + bot_bridge summary."""
    key = b"638udh3829162018"
    iv = b"fedcba9876543210"
    prefix = sanitize_filename(ins.split(".")[0], "batch") + "_"
    out_path = os.path.join(
        out_dir, f"{prefix}{sanitize_filename(str(topic_name), 'topic')}.txt"
    )

    for item in topic_items:
        b64 = (item.get("download_link") or item.get("pdf_link") or "").strip()
        if not b64:
            continue

        raw_title = str(item.get("Title") or "Lecture")
        clean_title = sanitize_filename(
            raw_title.replace(" : ", " ")
            .replace(" :- ", " ")
            .replace(":-", " ")
            .replace("&", " "),
            "Lecture",
        )

        try:
            ciphertext = b64decode(b64.encode("utf-8"))
            cipher = AES.new(key, AES.MODE_CBC, iv)
            decrypted = (
                unpad(cipher.decrypt(ciphertext), AES.block_size)
                .decode("utf-8", errors="ignore")
                .strip()
            )
        except Exception:
            decrypted = b64

        if decrypted:
            with open(out_path, "a", encoding="utf-8") as f:
                f.write(f"{clean_title}:{decrypted}\n")

    if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
        summary = extract_from_txt(txt_path=out_path)
        return out_path, summary

    return None, {"total": 0, "pdfs": [], "videos": [], "others": []}


@app.on_message(filters.command(["txt"]))
async def account_login(bot: Client, m: Message):
    editable = await m.reply_text(
        "Copy & Paste any one Institute API Host:\n"
        "• **Ankit With Rojgar**: `rozgarapinew.teachx.in`\n"
        "• **The Last Exam**: `lastexamapi.teachx.in`\n"
        "• **The Mission Institute**: `missionapi.appx.co.in`"
    )
    input01: Message = await bot.listen(editable.chat.id)
    ins = (input01.text or "").strip().lower()
    if ins not in SUPPORTED_INSTITUTES:
        await editable.edit("**Header Not Valid** — Please choose one of the supported institute hosts.")
        return

    editable = await m.reply_text(
        "Send **ID & Password** in this format: `ID*Password`"
    )
    input1: Message = await bot.listen(editable.chat.id)
    email, password = parse_login_credentials(input1.text or "")
    try:
        await input1.delete()
    except Exception:
        pass

    if not email or not password:
        await editable.edit("❌ **Invalid Format!** Please send credentials as `ID*Password`.")
        return

    rwa_url = f"https://{ins}/post/login"
    hdr = {
        "Client-Service": "Appx",
        "Auth-Key": "appxapi",
        "User-ID": "-2",
        "Authorization": "",
        "User_app_category": "",
        "Language": "en",
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept-Encoding": "gzip, deflate",
        "User-Agent": "okhttp/4.9.1",
    }

    try:
        res = requests.post(rwa_url, data={"email": email, "password": password}, headers=hdr, timeout=25)
        output = res.json()
        data_block = output.get("data") or {}
        userid = str(data_block.get("userid", ""))
        token = str(data_block.get("token", ""))
        if not userid or not token:
            await editable.edit(f"❌ **Login Failed:** `{output.get('message', 'Invalid credentials')}`")
            return
    except Exception as exc:
        await editable.edit(f"❌ **Login Error:** `{exc}`")
        return

    hdr1 = {
        "Client-Service": "Appx",
        "Auth-Key": "appxapi",
        "User-ID": userid,
        "Authorization": token,
        "User_app_category": "",
        "Language": "en",
        "Host": ins,
        "User-Agent": "okhttp/4.9.1",
    }

    await editable.edit("**Login Successful**")

    try:
        res1 = requests.get(f"https://{ins}/get/mycourse?userid={userid}", headers=hdr1, timeout=25)
        b_data = res1.json().get("data") or []
    except Exception as exc:
        await editable.edit(f"❌ **Failed to fetch batches:** `{exc}`")
        return

    if not b_data:
        await editable.edit("❌ No purchased batches found.")
        return

    cool = ""
    batch_header = "**BATCH-ID - BATCH NAME**"
    for data in b_data:
        aa = f" `{data['id']}` - **{data['course_name']}**\n\n"
        if len(f"{cool}{aa}") > 3800:
            await m.reply_text(f"**You have these batches:**\n\n{batch_header}\n\n{cool}")
            cool = ""
        cool += aa
    await editable.edit(f"**You have these batches:**\n\n{batch_header}\n\n{cool}")

    await m.reply_text("**Now send the Batch ID to extract**")
    input2: Message = await bot.listen(editable.chat.id)
    raw_text2 = (input2.text or "").strip()

    try:
        res2 = requests.get(
            f"https://{ins}/get/allsubjectfrmlivecourseclass?courseid={raw_text2}",
            headers=hdr1,
            timeout=25,
        ).json()
        subj_list = res2.get("data") or []
    except Exception as exc:
        await m.reply_text(f"❌ **Failed to fetch subjects:** `{exc}`")
        return

    subj_lines = "\n".join(
        f"`{s.get('subjectid')}` - **{s.get('subject_name', 'Subject')}**"
        for s in subj_list
    ) or str(subj_list)
    await m.reply_text(f"**Subjects:**\n\n{subj_lines}\n\n**Send the Subject ID from above**")
    input3: Message = await bot.listen(editable.chat.id)
    raw_text3 = (input3.text or "").strip()

    try:
        res3 = fetch_topics_response(ins, raw_text2, raw_text3, hdr1)
        b_data2 = res3.json().get("data") or []
    except Exception as exc:
        await m.reply_text(f"❌ **Failed to fetch topics:** `{exc}`")
        return

    if not b_data2:
        await m.reply_text("❌ No topics found for this subject.")
        return

    vj = "&".join(str(item["topicid"]) for item in b_data2)
    t_name = b_data2[-1].get("topic_name", "topic")
    topic_lines = "\n".join(
        f"`{item['topicid']}` - **{item['topic_name']}**" for item in b_data2
    )
    await m.reply_text(f"**Topics:**\n\n{topic_lines[:3800]}")

    await m.reply_text(
        "Now send the **Topic IDs** separated by `&` (e.g. `1&2&3`):\n\n"
        f"**Full subject:**\n`{vj}`"
    )
    input4: Message = await bot.listen(editable.chat.id)
    raw_text4 = (input4.text or "").strip()

    hdr11 = {
        "Host": ins,
        "Client-Service": "Appx",
        "Auth-Key": "appxapi",
        "User-Id": userid,
        "Authorization": token,
    }
    concept_id = SUPPORTED_INSTITUTES[ins]

    all_items = []
    try:
        for topic_id in [t.strip() for t in raw_text4.split("&") if t.strip()]:
            url = (
                f"https://{ins}/get/livecourseclassbycoursesubtopconceptapiv3"
                f"?topicid={topic_id}&start=-1&courseid={raw_text2}&subjectid={raw_text3}"
            )
            if concept_id:
                url += f"&conceptid={concept_id}"
            res4 = requests.get(url, headers=hdr11, timeout=25).json()
            all_items.extend(res4.get("data") or [])

        out_path, summary = write_decrypted_txt_and_summarize(ins, t_name, all_items)
        if not out_path:
            await m.reply_text("❌ No extractable links found for the selected topics.")
            return

        caption = (
            f"✅ **Extraction Complete** (`{ins}`)\n"
            f"• Total Links: `{summary.get('total', 0)}`\n"
            f"• Videos: `{len(summary.get('videos', []))}`\n"
            f"• PDFs: `{len(summary.get('pdfs', []))}`\n"
            f"• Others: `{len(summary.get('others', []))}`"
        )
        await m.reply_document(out_path, caption=caption)
        try:
            os.remove(out_path)
        except OSError:
            pass
    except Exception as exc:
        await m.reply_text(f"❌ **Extraction Error:** `{exc}`")
    await m.reply_text("Done")
