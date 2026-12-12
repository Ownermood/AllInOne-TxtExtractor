import asyncio
import json
import logging
import math
import os
import re
import subprocess
import sys
import time
import unicodedata
import uuid
from datetime import datetime
from subprocess import getstatusoutput

import pytz
import requests
from pyrogram import Client, filters

from Extractor import app
from Extractor.core import ux
from config import PREMIUM_LOGS, join

try:
    from Extractor.modules.txt_archive import archive_txt as _archive_txt
except Exception:
    async def _archive_txt(*_a, **_k):
        return None

LOGGER = logging.getLogger("Extractor.pw")

PW_ORG_ID = "5eb393ee95fab7468a79d189"
PW_CLIENT_ID = "system-admin"
PW_CLIENT_SECRET = "KjPXuAVfC5xbmgreETNMaL7z"

india_timezone = pytz.timezone('Asia/Kolkata')
current_time = datetime.now(india_timezone)
time_new = current_time.strftime("%d-%m-%Y %I:%M %p")


def clean_pw_token(raw: str) -> str:
    """Strip quotes, backticks, whitespace, and optional 'Bearer ' prefix from a pasted PW token."""
    token = (raw or "").strip().strip("`\"' \n\r\t")
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    return "".join(token.split())


def normalize_indian_mobile(raw: str) -> str:
    """Normalize a 10-digit Indian mobile number (strips spaces, +91, leading 0)."""
    digits = re.sub(r"\D+", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


def build_pw_headers(token: str | None = None, client_type: str = "WEB") -> dict[str, str]:
    """Build up-to-date PenPencil/PW API headers with fresh randomId UUID."""
    ctype = (client_type or "WEB").upper()
    headers = {
        "client-id": PW_ORG_ID,
        "client-type": ctype,
        "client-version": "4.1.0" if ctype == "WEB" else "14.12.0",
        "randomId": str(uuid.uuid4()),
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": "https://www.pw.live",
        "Referer": "https://www.pw.live/",
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/128.0.0.0 Mobile Safari/537.36"
        ),
    }
    if token:
        headers["Authorization"] = f"Bearer {clean_pw_token(token)}"
    return headers


def parse_pw_error(status_code: int, body_text: str) -> str:
    """Extract a readable, honest error message from PenPencil HTTP responses."""
    raw = (body_text or "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                err = parsed.get("error")
                if isinstance(err, dict):
                    msg = err.get("message") or err.get("msg") or err.get("error")
                    if msg:
                        return f"HTTP {status_code}: {msg}"
                elif isinstance(err, str) and err:
                    return f"HTTP {status_code}: {err}"
                for key in ("message", "msg", "error_description"):
                    if parsed.get(key):
                        return f"HTTP {status_code}: {parsed[key]}"
        except Exception:
            pass
        lower = raw.lower()
        if "cloudflare" in lower or "just a moment" in lower or "turnstile" in lower or "captcha" in lower:
            return f"HTTP {status_code}: Blocked by Cloudflare/CAPTCHA verification"
        snippet = re.sub(r"\s+", " ", raw)[:160]
        return f"HTTP {status_code}: {snippet}"
    return f"HTTP {status_code}: Empty response from server"


def send_pw_otp_sync(mobile: str, sms_types: tuple[int, ...] = (0, 1)) -> tuple[bool, str, int]:
    """Send PW OTP via PenPencil API with status/body validation and terminal error logging.

    Returns (success, detail_message, sms_type_used).
    """
    payload = {
        "username": mobile,
        "countryCode": "+91",
        "organizationId": PW_ORG_ID,
    }
    last_error = "Unknown OTP error"
    for sms_type in sms_types:
        url = f"https://api.penpencil.co/v1/users/get-otp?smsType={sms_type}"
        headers = build_pw_headers(client_type="WEB")
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=20)
            body_text = resp.text or ""
            LOGGER.info("PW get-otp (smsType=%s) -> HTTP %s", sms_type, resp.status_code)
            try:
                parsed = resp.json() if body_text.strip() else {}
            except Exception:
                parsed = {}

            if resp.status_code in (200, 201) and isinstance(parsed, dict) and parsed.get("success") is True:
                channel = "WhatsApp" if sms_type == 1 else "SMS"
                return True, f"OTP sent via {channel}", sms_type

            last_error = parse_pw_error(resp.status_code, body_text)
            LOGGER.error("PW get-otp failed (smsType=%s): %s", sms_type, last_error)

            # Stop immediately on rate limit or anti-bot/CAPTCHA gate (do not retry/bypass)
            low = last_error.lower()
            if resp.status_code == 429 or any(k in low for k in ("captcha", "cloudflare", "turnstile", "too many", "limit")):
                return False, last_error, sms_type
        except Exception as exc:
            last_error = f"Network error: {exc}"
            LOGGER.exception("PW get-otp exception (smsType=%s): %s", sms_type, exc)

    return False, last_error, sms_types[-1]


def verify_pw_otp_sync(mobile: str, otp: str) -> tuple[str | None, str]:
    """Verify PW OTP via /v3/oauth/token with required headers and terminal error logging."""
    headers = build_pw_headers(client_type="WEB")
    token_payload = {
        "username": mobile,
        "otp": otp,
        "client_id": PW_CLIENT_ID,
        "client_secret": PW_CLIENT_SECRET,
        "grant_type": "password",
        "organizationId": PW_ORG_ID,
        "latitude": 0,
        "longitude": 0,
    }
    try:
        resp = requests.post(
            "https://api.penpencil.co/v3/oauth/token",
            headers=headers,
            json=token_payload,
            timeout=20,
        )
        body_text = resp.text or ""
        LOGGER.info("PW oauth/token -> HTTP %s", resp.status_code)
        try:
            parsed = resp.json() if body_text.strip() else {}
        except Exception:
            parsed = {}
        token = (parsed.get("data") or {}).get("access_token") if isinstance(parsed, dict) else None
        if token:
            return token, ""
        err = parse_pw_error(resp.status_code, body_text)
        LOGGER.error("PW oauth/token failed: %s", err)
        return None, err
    except Exception as exc:
        LOGGER.exception("PW oauth/token exception: %s", exc)
        return None, f"Network error: {exc}"


def extract_mpd_info(url):
    # Extract base MPD URL (everything before parentId if it exists)
    base_url = url.split('parentId=')[0].rstrip('&') if 'parentId=' in url else url
    
    # Extract parentId and childId
    parent_match = re.search(r'parentId=([^&]+)', url)
    child_match = re.search(r'childId=([^&]+)', url)
    
    parent_id = parent_match.group(1) if parent_match else None
    child_id = child_match.group(1) if child_match else None
    
    # If we have both IDs, combine them with the base URL
    if parent_id and child_id:
        final_url = f"{base_url}?parentId={parent_id}&childId={child_id}"
    else:
        final_url = base_url
        
    return final_url

def clean_text(text):
    if not text:
        return ""
    # Remove control characters and normalize
    text = "".join(ch for ch in text if unicodedata.category(ch)[0] != "C")
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')
    # Replace problematic characters
    text = text.replace(":", "_").replace("/", "_").replace("|", "_").replace("\\", "_")
    return text

@app.on_message(filters.command(["pw"]))
async def pw_login(app, message):
    filename = None
    LOGGER.info("PW login triggered in chat %s", message.chat.id)
    try:
        try:
            query_msg = await app.ask(
                chat_id=message.chat.id,
                text=ux.card(
                    "⚡ PHYSICS WALLAH LOGIN",
                    "In me se koi ek bhejo:\n"
                    "🎫 PW Access Token (recommended)\n"
                    "📱 10-digit Mobile No. (bina +91)\n\n"
                    "👉 PW aksar bot OTP block karta hai, isliye token best hai.",
                ),
                timeout=300,
            )
        except asyncio.TimeoutError:
            await message.reply_text(ux.card("⚡ PHYSICS WALLAH LOGIN", ux.fail("Time out — kuch nahi aaya. /pw dobara bhejo.")))
            return

        user_input = (query_msg.text or "").strip()
        cleaned_token = clean_pw_token(user_input)
        mobile_candidate = normalize_indian_mobile(user_input)
        is_phone_input = bool(re.fullmatch(r"[\d+\-\s()]+", user_input)) and len(mobile_candidate) == 10

        if is_phone_input:
            mob = mobile_candidate
            LOGGER.info("PW login attempting OTP for mobile ending in %s", mob[-4:])
            status = await app.send_message(message.chat.id, ux.card("⚡ PHYSICS WALLAH LOGIN", ux.working("OTP bhej raha hoon…")))

            try:
                ok, detail, sms_type_used = await asyncio.wait_for(
                    asyncio.to_thread(send_pw_otp_sync, mob), timeout=60
                )
            except asyncio.TimeoutError:
                ok, detail, sms_type_used = False, "PW server ne time pe jawab nahi diya", 0

            if not ok:
                await status.edit_text(ux.card(
                    "⚡ PHYSICS WALLAH LOGIN",
                    ux.fail(f"OTP nahi bhej paaya\nReason: `{detail}`") + "\n\n"
                    "👉 PW aksar automated OTP block karta hai. `pw.live` pe browser me login karke "
                    "apna `TOKEN` copy karo, phir `/pw` ke saath wahi token bhejo.",
                ))
                return

            channel_lbl = "WhatsApp" if sms_type_used == 1 else "SMS"
            await status.edit_text(ux.card(
                "⚡ PHYSICS WALLAH LOGIN",
                ux.ok(f"OTP chala gaya ({channel_lbl} pe)") + "\n" + ux.info("Apna OTP yahan bhejo"),
            ))
            try:
                otp_msg = await app.ask(message.chat.id, text=ux.info("Jo OTP aaya wahi yahan likho"), timeout=300)
            except asyncio.TimeoutError:
                await message.reply_text(ux.card("⚡ PHYSICS WALLAH LOGIN", ux.fail("Time out — OTP nahi aaya. /pw dobara bhejo.")))
                return
            otp = (otp_msg.text or "").strip()

            status = await app.send_message(message.chat.id, ux.card("⚡ PHYSICS WALLAH LOGIN", ux.working("OTP verify kar raha hoon…")))
            try:
                token, err = await asyncio.wait_for(
                    asyncio.to_thread(verify_pw_otp_sync, mob, otp), timeout=60
                )
            except asyncio.TimeoutError:
                token, err = None, "PW server ne time pe jawab nahi diya"
            if not token:
                await status.edit_text(ux.card("⚡ PHYSICS WALLAH LOGIN", ux.fail(f"Login nahi hua\nReason: `{err}`")))
                return
            await status.edit_text(ux.card("⚡ PHYSICS WALLAH LOGIN", ux.ok("OTP verify ho gaya")))

            dl = ux.card("⚡ PHYSICS WALLAH LOGIN", ux.ok("Login successful") + f"\n🔑 Token: `{token}`")
            await message.reply_text(ux.card(
                "⚡ PHYSICS WALLAH LOGIN",
                ux.ok("Login ho gaya — session save ho gaya") + f"\n🔑 Token: `{token}`",
            ))
            await app.send_message(PREMIUM_LOGS, dl)

        elif len(cleaned_token) >= 20 and "." in cleaned_token:
            token = cleaned_token
        elif cleaned_token.startswith("e") and len(cleaned_token) >= 20:
            token = cleaned_token
        else:
            await message.reply_text(ux.card(
                "⚡ PHYSICS WALLAH LOGIN",
                ux.fail("Galat input") + "\n" + ux.info("10-digit mobile number ya ek valid PW access token bhejo."),
            ))
            return

        headers = build_pw_headers(token=token, client_type="WEB")

        resp = await asyncio.to_thread(
            requests.get,
            "https://api.penpencil.co/v3/batches/my-batches?mode=1&amount=paid&page=1",
            headers=headers,
            timeout=25,
        )
        if resp.status_code != 200:
            err = parse_pw_error(resp.status_code, resp.text or "")
            LOGGER.error("PW my-batches failed: %s", err)
            await message.reply_text(ux.card("⚡ PHYSICS WALLAH", ux.fail(f"Batches nahi mile\nReason: `{err}`")))
            return
        batch_response = resp.json()

        batches = batch_response.get("data", [])
        if not batches:
            await message.reply_text(ux.card("⚡ PHYSICS WALLAH", ux.fail("Is account me koi paid batch nahi mila.")))
            return

        batch_lines = ""
        batch_map = {}
        batch_order = []
        for idx, batch in enumerate(batches, start=1):
            bi = batch.get("_id")
            bn = batch.get("name")
            batch_lines += f"{idx}. {bn}\n   🆔 `{bi}`\n"
            batch_map[bi] = bn
            batch_order.append((bi, bn))

        try:
            target_id_msg = await app.ask(
                message.chat.id,
                text=ux.card(
                    "⚡ PW — YOUR BATCHES",
                    batch_lines + "\n" + ux.info(f"Number (1-{len(batch_order)}) ya Course ID bhejo"),
                ),
                timeout=300,
            )
        except asyncio.TimeoutError:
            await message.reply_text(ux.card("⚡ PHYSICS WALLAH", ux.fail("Time out — Course ID nahi aaya. /pw dobara bhejo.")))
            return
        pick = (target_id_msg.text or "").strip()

        if pick.isdigit() and 1 <= int(pick) <= len(batch_order):
            target_id, batch_name = batch_order[int(pick) - 1]
        elif pick in batch_map:
            target_id, batch_name = pick, batch_map[pick]
        else:
            await message.reply_text(ux.card("⚡ PHYSICS WALLAH", ux.fail("Galat number ya Course ID — dobara try karo.")))
            return

        filename = f"{clean_text(batch_name) or target_id}.txt"

        status = await app.send_message(
            chat_id=message.chat.id,
            text=ux.card("⚡ PHYSICS WALLAH", ux.working(f"Batch details la raha hoon: {batch_name}…")),
        )
        course_resp = await asyncio.to_thread(
            requests.get,
            f"https://api.penpencil.co/v3/batches/{target_id}/details",
            headers=headers,
            timeout=25,
        )
        if course_resp.status_code != 200:
            err = parse_pw_error(course_resp.status_code, course_resp.text or "")
            LOGGER.error("PW batch details failed (%s): %s", target_id, err)
            await status.edit_text(ux.card("⚡ PHYSICS WALLAH", ux.fail(f"Batch details nahi mile\nReason: `{err}`")))
            return
        course_response = course_resp.json()

        subjects = course_response.get("data", {}).get("subjects", [])
        if not subjects:
            await status.edit_text(ux.card("⚡ PHYSICS WALLAH", ux.fail("Is course me koi subject nahi mila.")))
            return

        total_subj = len(subjects)
        link_count = 0
        last_edit = 0.0

        def _bar(done, total, width=10):
            filled = int(round(width * done / total)) if total else 0
            filled = max(0, min(width, filled))
            return "▓" * filled + "░" * (width - filled)

        with open(filename, 'w', encoding='utf-8') as f:
            for s_idx, subject in enumerate(subjects, start=1):
                si = subject.get("_id")
                sn = clean_text(subject.get("subject", ""))

                now = time.monotonic()
                if s_idx == 1 or now - last_edit >= 3:
                    try:
                        await status.edit_text(ux.card(
                            "⚡ PHYSICS WALLAH",
                            f"📚 {batch_name}\n"
                            f"{ux.working(f'Subjects {s_idx}/{total_subj} · {sn}')}\n"
                            f"{_bar(s_idx, total_subj)} {int(s_idx * 100 / total_subj)}%\n"
                            f"🔗 Links: {link_count}",
                        ))
                        last_edit = now
                    except Exception:
                        pass

                for page in range(1, 12):
                    c_resp = await asyncio.to_thread(
                        requests.get,
                        f"https://api.penpencil.co/v2/batches/{target_id}/subject/{si}/contents?page={page}&contentType=exercises-notes-videos",
                        headers=headers,
                        timeout=25,
                    )
                    if c_resp.status_code != 200:
                        LOGGER.warning(
                            "PW contents page=%s subject=%s returned HTTP %s",
                            page,
                            sn,
                            c_resp.status_code,
                        )
                        break
                    content_response = c_resp.json()
                    items = content_response.get("data", [])
                    if not items:
                        break

                    for item in items:
                        try:
                            topic = clean_text(item.get("topic", ""))
                            url = item.get("url", "")
                            if url:
                                if '.mpd' in url:
                                    final_url = extract_mpd_info(url)
                                    f.write(f"{topic}:{final_url}\n")
                                else:
                                    f.write(f"{topic}:{url}\n")
                                link_count += 1

                            for hw in item.get("homeworkIds", []):
                                for attachment in hw.get("attachmentIds", []):
                                    try:
                                        name = clean_text(attachment.get("name", ""))
                                        base_url = attachment.get("baseUrl", "")
                                        key = attachment.get("key", "")
                                        if key:
                                            full_url = f"{base_url}{key}"
                                            if '.mpd' in full_url:
                                                final_url = extract_mpd_info(full_url)
                                                f.write(f"{name}:{final_url}\n")
                                            else:
                                                f.write(f"{name}:{full_url}\n")
                                            link_count += 1
                                    except Exception as e:
                                        LOGGER.error("PW error processing attachment: %s", e)
                                        continue
                        except Exception as e:
                            LOGGER.error("PW error processing item: %s", e)
                            continue

        try:
            await status.edit_text(ux.card(
                "⚡ PHYSICS WALLAH",
                f"📚 {batch_name}\n"
                f"{ux.ok(f'Done · {total_subj}/{total_subj} subjects')}\n"
                f"{_bar(total_subj, total_subj)} 100%\n"
                f"🔗 Links: {link_count}\n"
                f"📄 TXT bhej raha hoon…",
            ))
        except Exception:
            pass

        up = f"PW login successful: `{token}`"
        captionn = ux.card("⚡ PHYSICS WALLAH (PW)", f"🎯 Batch: {batch_name}\n✳️ Batch ID: `{target_id}`")
        caption = ux.card(
            "⚡ PHYSICS WALLAH (PW)",
            f"🎯 Batch: {batch_name}\n"
            f"✳️ Batch ID: `{target_id}`\n"
            f"🌐 Join: {join}\n"
            f"❄️ Date: {time_new}\n"
            f"{ux.LINE}\n"
            f"🚀 Extracted by: {ux.credit_link()}",
        )

        await app.send_document(chat_id=message.chat.id, document=filename, caption=caption)
        await app.send_document(PREMIUM_LOGS, document=filename, caption=captionn)
        await app.send_message(PREMIUM_LOGS, up)
        await _archive_txt(app, filename, "PW", batch_name=batch_name, batch_id=target_id)

    except Exception as e:
        LOGGER.exception("Unhandled error in pw_login: %s", e)
        error_msg = str(e)
        error_msg = clean_text(error_msg[:200]) + "..." if len(error_msg) > 200 else clean_text(error_msg)
        await message.reply_text(ux.card("⚡ PHYSICS WALLAH", ux.fail(f"Kuch gadbad ho gayi\nReason: `{error_msg}`")))
    finally:
        if filename and os.path.exists(filename):
            try:
                os.remove(filename)
            except OSError:
                pass
