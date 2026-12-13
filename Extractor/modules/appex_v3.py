import requests
import re as _re_mod
import threading
import json
import cloudscraper
from pyrogram import filters
from Extractor import app
from Extractor.core import ux
from Extractor.core.appx_folder import busy_wait
import os
import asyncio
import aiohttp
import base64
from Crypto.Cipher import AES
from Extractor.modules.mix import v2_new
from Crypto.Util.Padding import unpad
from base64 import b64decode
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor

try:
    # Shared uploader globals: the /stop command sets cancel_requested / processing_request.
    import globals as _up_globals
except Exception:
    _up_globals = None

try:
    from Extractor.modules.txt_archive import archive_txt as _archive_txt
except Exception:
    async def _archive_txt(*_a, **_k):  # best-effort: never break extraction
        return None
import time 
from config import PREMIUM_LOGS, join
from datetime import datetime
import pytz
import config 

join = config.join
india_timezone = pytz.timezone('Asia/Kolkata')
current_time = datetime.now(india_timezone)
time_new = current_time.strftime("%d-%m-%Y %I:%M %p")



def decrypt(enc):
    enc = b64decode(enc.split(':')[0])
    key = '638udh3829162018'.encode('utf-8')
    iv = 'fedcba9876543210'.encode('utf-8')
    if len(enc) == 0:
        return ""
    cipher = AES.new(key, AES.MODE_CBC, iv)
    plaintext = unpad(cipher.decrypt(enc), AES.block_size)
    return plaintext.decode('utf-8')

def decode_base64(encoded_str):
    try:
        decoded_bytes = base64.b64decode(encoded_str)
        decoded_str = decoded_bytes.decode('utf-8')
        return decoded_str
    except Exception as e:
        return f"Error decoding string: {e}"
async def fetch(session, url, headers):
    try:
        async with session.get(url, headers=headers) as response:
            if response.status != 200:
                print(f"Error fetching {url}: {response.status}")
                return {}
            content = await response.text()
            
            soup = BeautifulSoup(content, 'html.parser')
            return json.loads(str(soup))
    except Exception as e:
        print(f"An error occurred while fetching {url}: {str(e)}")
        return {}


async def fetch_json(session, url, headers, tries=10, on_wait=None):
    """GET JSON with 429/5xx backoff (honours Retry-After).

    Returns (data, err): data is a dict on success, or None on failure with a
    short internal `err` tag. Never surfaces the URL or raw exception text —
    callers show a plain English message instead. A busy reply waits exactly
    the server's Retry-After, or a short 2s..15s backoff (busy_wait), and
    `on_wait(seconds)` is told so the progress card can show it.
    """
    last = "no response"
    for attempt in range(1, tries + 1):
        wait = None
        try:
            async with session.get(url, headers=headers) as response:
                st = response.status
                if st == 429 or st >= 500:
                    wait = busy_wait(response.headers.get("Retry-After", ""), attempt)
                    last = f"HTTP {st}"
                elif st != 200:
                    return None, f"HTTP {st}"
                else:
                    content = await response.text()
                    soup = BeautifulSoup(content, 'html.parser')
                    return json.loads(str(soup)), None
        except Exception:
            last = "network error"
            wait = busy_wait("", attempt)
        if attempt == tries:
            break
        if on_wait:
            try:
                await on_wait(wait)
            except Exception:
                pass
        await asyncio.sleep(wait)
    return None, last


async def handle_course(session, api_base, bi, si, sn, topic, hdr1):
    ti = topic.get("topicid")
    tn = topic.get("topic_name")
    
    url = f"{api_base}/get/livecourseclassbycoursesubtopconceptapiv3?courseid={bi}&subjectid={si}&topicid={ti}&conceptid=&start=-1"
    r3 = await fetch(session, url, hdr1)
    video_data = sorted(r3.get("data", []), key=lambda x: x.get("id"))  

    
    tasks = [process_video(session, api_base, bi, si, sn, ti, tn, video, hdr1) for video in video_data]
    results = await asyncio.gather(*tasks)
    
    return [line for lines in results if lines for line in lines]

async def process_video(session, api_base, bi, si, sn, ti, tn, video, hdr1):
    vi = video.get("id")
    vn = video.get("Title")
    lines = []
    
    try:
        r4 = await fetch(session, f"{api_base}/get/fetchVideoDetailsById?course_id={bi}&video_id={vi}&ytflag=0&folder_wise_course=0", hdr1)
        
        if not r4 or not r4.get("data"):
            print(f"Skipping video ID {vi}: No data found.")
            return None

        vt = r4.get("data", {}).get("Title", "")
        vl = r4.get("data", {}).get("download_link", "")
        fl = r4.get("data", {}).get("video_id", "")
        
        if fl:
            dfl = decrypt(fl)
            final_link = f"https://youtu.be/{dfl}"
            lines.append(f"{vt}:{final_link}\n")

        if vl:
            dvl = decrypt(vl)
            if ".pdf" not in dvl: 
                lines.append(f"{vt}:{dvl}\n")
                 
        else:
            encrypted_links = r4.get("data", {}).get("encrypted_links", [])
            if encrypted_links:
                first_link = encrypted_links[0]
                a = first_link.get("path")
                k = first_link.get("key")
                if a and k:
                    da = decrypt(a)
                    k1 = decrypt(k)
                    k2 = decode_base64(k1)
                    lines.append(f"{vt}:{da}*{k2}\n")
                elif a:
                    da = decrypt(a)
                    lines.append(f"{vt}:{da}\n")
        
        if "material_type" in r4.get("data", {}):
            mt = r4["data"]["material_type"]
            if mt == "PDF":
                p1 = r4["data"].get("pdf_link", "")
                pk1 = r4["data"].get("pdf_encryption_key", "")
                p2 = r4["data"].get("pdf_link2", "")
                pk2 = r4["data"].get("pdf2_encryption_key", "")
                
                if p1 and pk1:
                    dp1 = decrypt(p1)
                    depk1 = decrypt(pk1)
                    if depk1 == "abcdefg":
                        lines.append(f"{vt}:{dp1}\n")
                    else:
                        lines.append(f"{vt}:{dp1}*{depk1}\n")
                if p2 and pk2:
                    dp2 = decrypt(p2)
                    depk2 = decrypt(pk2)
                    if depk2 == "abcdefg":
                        lines.append(f"{vt}:{dp2}\n")
                    else:
                        lines.append(f"{vt}:{dp2}*{depk2}\n")

        
        if "material_type" in r4.get("data", {}):
            mt = r4["data"]["material_type"]
            if mt == "VIDEO":
                p1 = r4["data"].get("pdf_link", "")
                pk1 = r4["data"].get("pdf_encryption_key", "")
                p2 = r4["data"].get("pdf_link2", "")
                pk2 = r4["data"].get("pdf2_encryption_key", "")
                
                if p1 and pk1:
                    dp1 = decrypt(p1)
                    depk1 = decrypt(pk1)
                    if depk1 == "abcdefg":
                        lines.append(f"{vt}:{dp1}\n")
                    else:
                        lines.append(f"{vt}:{dp1}*{depk1}\n")
                if p2 and pk2:
                    dp2 = decrypt(p2)
                    depk2 = decrypt(pk2)
                    if depk2 == "abcdefg":
                        lines.append(f"{vt}:{dp2}\n")
                    else:
                        lines.append(f"{vt}:{dp2}*{depk2}\n")
                        
        return lines
    
    except Exception as e:
        print(f"An error occurred while processing video ID {vi}: {str(e)}")
        return None

            
            
_APPX_SESSION_FILE = "appx_sessions.json"


def _extract_userid_from_jwt(token: str) -> str:
    """Decode JWT payload (without signature check) to extract numeric AppX userid."""
    try:
        parts = (token or "").strip().split(".")
        if len(parts) >= 2:
            payload_b64 = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
            payload = json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8", "ignore"))
            if isinstance(payload, dict):
                for key in ("id", "userid", "user_id", "uid"):
                    val = payload.get(key)
                    if val is not None and str(val).strip():
                        return str(val).strip()
    except Exception:
        pass
    return ""


def _read_appx_sessions() -> dict:
    try:
        if os.path.exists(_APPX_SESSION_FILE):
            with open(_APPX_SESSION_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}


def _write_appx_sessions(data: dict) -> None:
    try:
        with open(_APPX_SESSION_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _get_saved_session(chat_id: int, api_base: str) -> dict | None:
    return _read_appx_sessions().get(f"{chat_id}:{api_base}")


def _save_appx_session(
    chat_id: int, api_base: str, userid: str, token: str, app_name: str, courses: list | None = None
) -> None:
    data = _read_appx_sessions()
    entry = {
        "userid": str(userid),
        "token": str(token),
        "api_base": api_base,
        "app_name": app_name.strip(),
        "saved_at": int(time.time()),
    }
    if courses:
        entry["courses"] = courses
    data[f"{chat_id}:{api_base}"] = entry
    _write_appx_sessions(data)


def _clear_appx_session(chat_id: int, api_base: str) -> None:
    data = _read_appx_sessions()
    if f"{chat_id}:{api_base}" in data:
        data.pop(f"{chat_id}:{api_base}", None)
        _write_appx_sessions(data)


def _clean_token(raw: str) -> str:
    """Strip backticks, quotes, newlines, and optional Bearer prefix from pasted tokens."""
    t = (raw or "").strip().strip("`\"' \n\r\t")
    if t.lower().startswith("bearer "):
        t = t[7:].strip()
    return "".join(t.split())


def _parse_retry_after(err: str):
    """Pull a Retry-After seconds value out of a '... (Retry-After 42s)' marker.
    Returns an int capped at 120, or None when absent/unparseable."""
    try:
        m = _re_mod.search(r"Retry-After\s*(\d+)", err or "")
        if m:
            return max(1, min(int(m.group(1)), 120))
    except Exception:
        pass
    return None


def _fetch_my_courses(scraper, api_base: str, userid: str, headers: dict) -> tuple[list, str]:
    """Fetch courses cleanly from AppX endpoints with polite HTTP 429 handling."""
    hdr = dict(headers)
    hdr.setdefault("Accept", "application/json, text/plain, */*")
    hdr.setdefault(
        "User-Agent",
        "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36",
    )

    endpoints = [
        f"{api_base}/get/mycoursev2?userid={userid}",
        f"{api_base}/get/mycourse?userid={userid}",
    ]
    errors: list[str] = []

    for url in endpoints:
        try:
            resp = scraper.get(url, headers=hdr, timeout=25)
            if resp.status_code == 429:
                # Return a 429 marker immediately; the async caller does the
                # (non-blocking) wait and retry so the bot doesn't freeze.
                retry_after = (resp.headers.get("Retry-After", "") or "").strip()
                tag = f" (Retry-After {retry_after})" if retry_after else ""
                return [], f"HTTP 429: Too Many Requests{tag}"
            body_text = (resp.text or "").lstrip("\ufeff").strip()
            if not body_text:
                errors.append(f"HTTP {resp.status_code} (empty body)")
                continue
            if body_text[0] not in "{[":
                snippet = body_text[:100].replace("\n", " ")
                errors.append(f"HTTP {resp.status_code}: {snippet}")
                continue
            parsed = json.loads(body_text)
            if isinstance(parsed, dict):
                courses = parsed.get("data")
                if isinstance(courses, list) and courses:
                    return courses, ""
                msg = parsed.get("message") or parsed.get("msg") or ""
                status_code = parsed.get("status", resp.status_code)
                if msg:
                    errors.append(f"Status {status_code}: {msg}")
                else:
                    errors.append(f"Status {status_code}: empty course list")
        except Exception as exc:
            errors.append(str(exc))
            continue

    return [], (errors[0] if errors else "Unknown server error")


@app.on_message(filters.command(["appx_logout"]))
async def appx_logout_cmd(_, message):
    data = _read_appx_sessions()
    prefix = f"{message.chat.id}:"
    removed = [k for k in list(data.keys()) if k.startswith(prefix)]
    for k in removed:
        data.pop(k, None)
    _write_appx_sessions(data)
    await message.reply_text(f"✅ Cleared `{len(removed)}` saved AppX login session(s).")


THREADPOOL = ThreadPoolExecutor(max_workers=1000)


@app.on_message(filters.command(["appxm"]))
async def appex_v3_txt(app, message, api="", name="AppX"):
    if not api:
        api_prompt = await app.ask(message.chat.id, "**Send AppX API Host**\nExample: `yesofficerapi.classx.co.in`")
        api = (api_prompt.text or "").strip()
        if not api:
            return await message.reply_text("❌ Invalid API host.")

    api_base = api.replace("http://", "https://").rstrip("/") if api.startswith(("http://", "https://")) else f"https://{api.rstrip('/')}"
    app_name = (
        api_base.replace("http://", " ")
        .replace("https://", " ")
        .replace("api.classx.co.in", " ")
        .replace("api.akamai.net.in", " ")
        .replace("apinew.teachx.in", " ")
        .replace("api.cloudflare.net.in", " ")
        .replace("api.appx.co.in", " ")
        .replace("/", " ")
        .strip()
        or name
    )

    scraper = cloudscraper.create_scraper()
    userid = ""
    token = ""
    raw_text = ""
    courses: list = []
    auto_logged = False

    # 1. Try reusing saved login session first (uses cached course list to avoid HTTP 429!)
    saved = _get_saved_session(message.chat.id, api_base)
    if saved and saved.get("token"):
        s_token = str(saved["token"]).strip()
        s_uid = str(saved.get("userid") or _extract_userid_from_jwt(s_token) or "1234")
        s_hdr = {
            "Client-Service": "Appx",
            "source": "website",
            "Auth-Key": "appxapi",
            "Authorization": s_token,
            "User-ID": s_uid,
        }
        cached_courses = saved.get("courses")
        saved_age = int(time.time()) - int(saved.get("saved_at", 0) or 0)
        if isinstance(cached_courses, list) and cached_courses and saved_age < 1800:
            courses = cached_courses
            userid, token, hdr1 = s_uid, s_token, s_hdr
            auto_logged = True
        else:
            # Refresh course list. On HTTP 429 auto-wait (non-blocking) and
            # retry the SAME fetch with growing backoff — the user never has to
            # retry by hand. Respect Retry-After when the server sends it.
            courses, _err = [], ""
            _wait_msg = None
            for _att in range(1, 6):
                courses, _err = _fetch_my_courses(scraper, api_base, s_uid, s_hdr)
                if courses or "429" not in (_err or ""):
                    break
                _ra = _parse_retry_after(_err)
                _wait = _ra if _ra else min(15 * _att, 90)
                try:
                    _txt = (
                        f"⏸ **{app_name}** paused us briefly (HTTP 429).\n"
                        f"I'll retry automatically in `{_wait}s` — nothing for you to do."
                    )
                    if _wait_msg is None:
                        _wait_msg = await message.reply_text(_txt)
                    else:
                        await _wait_msg.edit_text(_txt)
                except Exception:
                    pass
                await asyncio.sleep(_wait)
            if _wait_msg is not None:
                try:
                    await _wait_msg.delete()
                except Exception:
                    pass
            if courses:
                userid, token, hdr1 = s_uid, s_token, s_hdr
                _save_appx_session(message.chat.id, api_base, userid, token, app_name, courses=courses)
                auto_logged = True
            elif "429" in (_err or ""):
                return await message.reply_text(
                    f"⏳ **{app_name}** is very busy right now (HTTP 429). I retried several times.\n"
                    "Your login is safe — send `/appxm` again in 2-3 minutes."
                )
            else:
                _clear_appx_session(message.chat.id, api_base)

    # 2. If no valid saved session, prompt for OTP / ID*Password / Direct Token login
    if not courses:
        input1 = await app.ask(
            message.chat.id,
            f"🔐 **Login — {app_name}**\n\n"
            "• 📱 **Mobile OTP:** Send 10-digit mobile number (e.g. `9876543210`)\n"
            "• 🔑 **ID & Password:** Send `MOBILE*PASSWORD`\n"
            "• 🎫 **Direct Token:** Paste your saved token\n\n"
            "_(Once logged in, your session is auto-saved so you won't need to login again!)_",
        )

        raw_text = (input1.text or "").strip()
        digits_only = raw_text.lstrip("+")

        if "*" in raw_text:
            email, password = raw_text.split("*", 1)
            raw_url = f"{api_base}/post/userLogin"
            headers = {
                "Auth-Key": "appxapi",
                "User-Id": "-2",
                "Authorization": "",
                "User_app_category": "",
                "Language": "en",
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept-Encoding": "gzip, deflate",
                "User-Agent": "okhttp/4.9.1",
            }
            data = {"email": email.strip(), "password": password.strip()}

            try:
                response = requests.post(raw_url, data=data, headers=headers, timeout=25).json()
                status = response.get("status")

                if status == 200:
                    userid = str(response["data"]["userid"])
                    token = response["data"]["token"]
                elif status == 203:
                    second_api_url = f"{api_base}/post/userLogin?extra_details=0"
                    second_headers = {
                        "auth-key": "appxapi",
                        "client-service": "Appx",
                        "source": "website",
                        "user-agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36",
                        "accept": "*/*",
                        "accept-language": "en-GB,en-US;q=0.9,en;q=0.8",
                    }
                    second_data = {
                        "source": "website",
                        "phone": email.strip(),
                        "email": email.strip(),
                        "password": password.strip(),
                        "extra_details": "1",
                    }
                    second_response = requests.post(second_api_url, headers=second_headers, data=second_data, timeout=25).json()
                    if second_response.get("status") == 200:
                        userid = str(second_response["data"]["userid"])
                        token = second_response["data"]["token"]
            except Exception as e:
                print(f"An error occurred: {str(e)}")
                return await message.reply_text("❌ Login failed. Please check credentials or try Mobile OTP login.")

            if not token:
                return await message.reply_text("❌ Login failed. Wrong ID/Password — try sending your 10-digit mobile number for OTP login.")

        elif digits_only.isdigit() and 10 <= len(digits_only) <= 13:
            mobile = digits_only[-10:]
            otp_headers = {
                "Client-Service": "Appx",
                "Auth-Key": "appxapi",
                "source": "website",
                "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/124.0.0.0 Mobile Safari/537.36",
            }
            try:
                async with aiohttp.ClientSession() as otp_session:
                    async with otp_session.get(f"{api_base}/get/sendotp?phone={mobile}", headers=otp_headers) as resp:
                        otp_resp = await resp.json(content_type=None)
            except Exception as e:
                return await message.reply_text(f"❌ Failed to send OTP: `{e}`")

            if otp_resp.get("status") != 200:
                err_msg = otp_resp.get("message") or otp_resp.get("msg") or str(otp_resp)
                return await message.reply_text(f"❌ OTP send failed: `{err_msg}`")

            otp_msg = await app.ask(
                message.chat.id,
                f"✅ **OTP sent to `{mobile}`!**\n\nPlease enter the OTP you received:",
            )
            otp_code = (otp_msg.text or "").strip()

            verify_url = (
                f"{api_base}/get/otpverify?useremail={mobile}&otp={otp_code}"
                "&device_id=WebBrowser17267591437616qmd1cxx313&mydeviceid=&mydeviceid2="
            )
            try:
                async with aiohttp.ClientSession() as otp_session:
                    async with otp_session.get(verify_url, headers=otp_headers) as vresp:
                        vjson = await vresp.json(content_type=None)
            except Exception as e:
                return await message.reply_text(f"❌ OTP verification error: `{e}`")

            user_block = vjson.get("user") or vjson.get("data") or {}
            if vjson.get("status") != 200 or not isinstance(user_block, dict) or not user_block.get("token"):
                err_msg = vjson.get("message") or vjson.get("msg") or "Invalid or expired OTP"
                return await message.reply_text(f"❌ OTP verification failed: `{err_msg}`")

            token = str(user_block["token"]).strip()
            userid = str(user_block.get("userid") or user_block.get("id") or _extract_userid_from_jwt(token) or "1234")
            await message.reply_text(
                f"✅ **OTP Login Successful!** Session saved.\n\n🔑 Token:\n`{token}`"
            )

        else:
            token = _clean_token(raw_text)
            userid = _extract_userid_from_jwt(token)
            if not userid:
                return await message.reply_text(
                    "❌ Could not read User ID from token. Please paste a valid JWT token or login with your 10-digit Mobile OTP."
                )

        hdr1 = {
            "Client-Service": "Appx",
            "source": "website",
            "Auth-Key": "appxapi",
            "Authorization": token,
            "User-ID": userid,
        }

        courses, fetch_err = _fetch_my_courses(scraper, api_base, userid, hdr1)
        if not courses:
            return await message.reply_text(
                f"❌ Could not fetch courses for User ID `{userid}`.\n"
                f"Reason: `{fetch_err or 'No purchased batches or expired token'}`\n\n"
                "💡 Try logging in fresh with your **10-digit Mobile Number (OTP)**."
            )

        # Save verified session + courses cache for instant reuse (avoids HTTP 429)!
        _save_appx_session(message.chat.id, api_base, userid, token, app_name, courses=courses)

    # 3. Classify and display Purchased/Paid vs Free/Without-Purchase batches separately
    def _is_purchased_course(ct: dict) -> bool:
        for flag in ("is_purchased", "purchased", "purchase_status"):
            if flag in ct and ct[flag] is not None and str(ct[flag]).strip() != "":
                val = str(ct[flag]).strip().lower()
                return val in ("1", "true", "yes", "paid", "active")
        for flag in ("is_paid", "paid"):
            if flag in ct and ct[flag] is not None and str(ct[flag]).strip() != "":
                val = str(ct[flag]).strip().lower()
                if val in ("0", "false", "no", "free"):
                    return False
                if val in ("1", "true", "yes", "paid"):
                    return True
        raw_price = str(ct.get("price", "")).replace("₹", "").replace(",", "").strip().lower()
        if raw_price in ("", "0", "0.0", "0.00", "free", "none", "null"):
            return False
        try:
            return float(raw_price) > 0
        except ValueError:
            return True

    mc1 = {"data": courses}
    valid_ids: list[str] = []
    paid_ids: list[str] = []
    free_ids: list[str] = []
    batch_meta: dict[str, dict] = {}

    paid_lines: list[str] = []
    free_lines: list[str] = []

    for ct in courses:
        ci = str(ct.get("id", "")).strip()
        if not ci:
            continue
        cn = str(ct.get("course_name", "Course"))
        raw_price = ct.get("price", "")
        is_paid = _is_purchased_course(ct)
        valid_ids.append(ci)
        batch_meta[ci] = {
            "name": cn,
            "thumb": ct.get("course_thumbnail", ""),
            "start": ct.get("start_date", ""),
            "end": ct.get("end_date", ""),
            "price": raw_price,
            "is_paid": is_paid,
        }
        if is_paid:
            paid_ids.append(ci)
            price_tag = f" (₹{raw_price})" if str(raw_price).strip() not in ("", "0", "None") else ""
            paid_lines.append(f"• **`{ci}`** — `{cn}`{price_tag}")
        else:
            free_ids.append(ci)
            free_lines.append(f"• **`{ci}`** — `{cn}`")

    sections: list[str] = []
    if paid_lines:
        sections.append(
            f"💳 **PURCHASED / PAID BATCHES ({len(paid_ids)})**\n"
            "━━━━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(paid_lines)
        )
    if free_lines:
        sections.append(
            f"🆓 **FREE / WITHOUT-PURCHASE BATCHES ({len(free_ids)})**\n"
            "━━━━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(free_lines)
        )
    FFF = "\n\n".join(sections) if sections else "No batches found."

    dl = f"𝗔𝗽𝗽𝘅 𝗟𝗼𝗴𝗶𝗻 𝗦𝘂𝗰𝗲𝘀𝘀✅ for {app_name}\n{api_base}\n\n`{token}`\n\n{FFF}"
    # Full detail goes to the private logs channel only (inline if short).
    if len(FFF) <= 3500:
        try:
            await app.send_message(PREMIUM_LOGS, dl)
        except Exception:
            pass

    # One combined card (summary + how-to) — the only post-login card.
    _login_line = (ux.ok("Auto-login done (saved session)") + "\n") if auto_logged else ""
    _list_caption = ux.card(
        f"🎯 {app_name.upper()}",
        _login_line
        + f"📚 Total {len(valid_ids)} · 💳 Paid {len(paid_ids)} · 🆓 Free {len(free_ids)}\n"
        + ux.LINE + "\n"
        + "📥 Send a Course ID to extract:\n"
        + "• ID: <code>123</code> or <code>123&amp;456</code>\n"
        + "• Or: <code>paid</code> / <code>free</code> / <code>all</code>\n"
        + ux.info("/done to finish · /logout to switch account")
    )
    plain_FFF = FFF.replace("**", "").replace("`", "")
    file_path = ux.fname(app_name, "Batch List")
    with open(file_path, "w", encoding="utf-8") as file:
        file.write(
            f"Appx Login Success for {app_name}\n"
            f"Purchased/Paid: {len(paid_ids)} | Free/Without-Purchase: {len(free_ids)}\n\n"
            f"Token: {token}\n\n{plain_FFF}"
        )
    try:
        await app.send_document(message.chat.id, document=file_path, caption=_list_caption)
        if len(FFF) > 3500:
            await app.send_document(PREMIUM_LOGS, document=file_path, caption="Batches.")
    except Exception:
        await message.reply_text(_list_caption)
    finally:
        try:
            os.remove(file_path)
        except OSError:
            pass

    # 4. Continuous multi-batch loop. The card above (and the summary card after
    #    each run) already says how, so we just listen for the next Course ID —
    #    no extra prompt message.
    while True:
        try:
            input2 = await app.listen(message.chat.id, timeout=900)
        except asyncio.TimeoutError:
            await message.reply_text(ux.ok("Session saved. Send /appxm anytime — auto-login, no OTP needed."))
            return
        choice = (input2.text or "").strip()
        lower_choice = choice.lower()

        if lower_choice in ("/done", "done", "/cancel", "cancel", "exit", "stop"):
            await message.reply_text(ux.ok("Session saved. Next time it's auto-login — no OTP needed."))
            return

        if lower_choice in ("/logout", "logout"):
            _clear_appx_session(message.chat.id, api_base)
            await message.reply_text(ux.ok("Logged out — saved session cleared."))
            return

        if lower_choice == "all":
            batch_ids = list(valid_ids)
        elif lower_choice in ("paid", "purchased", "buy"):
            batch_ids = list(paid_ids)
            if not batch_ids:
                await message.reply_text("ℹ️ No purchased/paid batches found in this account. Try `free` or specific Course IDs.")
                continue
        elif lower_choice in ("free", "unpaid"):
            batch_ids = list(free_ids)
            if not batch_ids:
                await message.reply_text("ℹ️ No free/without-purchase batches found in this account. Try `paid` or specific Course IDs.")
                continue
        else:
            batch_ids = [b.strip() for b in choice.split("&") if b.strip() in valid_ids]

        if not batch_ids:
            await message.reply_text("❌ **Invalid Course ID(s).** Send valid IDs (`123`, `123&456`, `paid`, `free`, `all`), or `/done` to exit.")
            continue

        total_n = len(batch_ids)
        panel = await message.reply_text(
            ux.card("🎯 EXTRACTING", f"📦 Total {total_n}\n" + ux.working("Starting…"))
        )
        done_n = 0
        skip_n = 0
        fail_n = 0
        extracted_list = []  # (id, name) -> written to batch_list.txt at the end

        async def _panel_update(idx, name):
            # Single live progress panel (one message, edited in place).
            try:
                await panel.edit_text(ux.card(
                    "🎯 EXTRACTING",
                    f"📦 {name}\n"
                    f"⏳ {idx}/{total_n} · ✅ {done_n} · ⏭ {skip_n} · ❌ {fail_n}\n"
                    + ux.info("/stop anytime to cancel")
                ))
            except Exception:
                pass

        async def _fallback_v2(bid, bmeta, st):
            # Last resort: folder API. Reuse the single live panel (no extra
            # placeholder messages). Returns True only if it produced content.
            cname = bmeta.get("name", "Course")
            sname = cname.replace(":", "_").replace("/", "_")
            return await v2_new(
                app, message, token, userid, hdr1, app_name, bid, api_base,
                sname, st, bmeta.get("start", ""), bmeta.get("end", ""),
                bmeta.get("price", ""), None, None, None, panel=panel,
            )

        # Register this extraction as an active process so /stop can cancel it.
        if _up_globals is not None:
            _up_globals.processing_request = True
            _up_globals.cancel_requested = False

        for _idx, raw_text2 in enumerate(batch_ids, start=1):
            # Honour /stop between batches.
            if _up_globals is not None and getattr(_up_globals, "cancel_requested", False):
                skip_n = total_n - (done_n + fail_n)
                break

            # Small gap between batches on a multi-batch ("all") run so the
            # AppX server is hit less hard and 429s are less likely.
            if total_n > 1 and _idx > 1:
                await asyncio.sleep(1.5)

            meta = batch_meta.get(raw_text2, {})
            cp = meta.get("thumb", "")
            start_d = meta.get("start", "")
            end_d = meta.get("end", "")
            pricing = meta.get("price", "")
            _bname = str(meta.get("name", raw_text2))
            await _panel_update(_idx, _bname)
            start_time = time.time()

            # Fetch course_by_id with retry; on non-JSON/HTTP error fall back to v2_new
            # (direct subject fetch) instead of failing the batch outright.
            r = None
            fetch_err = None
            for _attempt in range(1, 6):
                try:
                    _resp = scraper.get(f"{api_base}/get/course_by_id?id={raw_text2}", headers=hdr1, timeout=25)
                    _status = getattr(_resp, "status_code", 0)
                    if _status == 429:
                        # Auto-wait and resume the same batch; respect Retry-After.
                        _wait = busy_wait(_resp.headers.get("Retry-After", ""), _attempt)
                        fetch_err = "HTTP 429 (rate limited)"
                        try:
                            await panel.edit_text(ux.card(
                                "🎯 EXTRACTING",
                                f"⏸ {_idx}/{total_n} · {_bname}\n"
                                f"Server busy (429) — auto-resuming in {_wait}s\n"
                                f"✅ {done_n} · ⏭ {skip_n} · ❌ {fail_n}"
                            ))
                        except Exception:
                            pass
                        await asyncio.sleep(_wait)
                        continue
                    if _status and _status != 200:
                        fetch_err = f"HTTP {_status}"
                        break
                    try:
                        r = _resp.json()
                        fetch_err = None
                        break
                    except Exception:
                        fetch_err = f"HTTP {_status or '?'} non-JSON"
                        break
                except Exception as e:
                    fetch_err = f"request error: {str(e)[:120]}"
                    await asyncio.sleep(2)
            if fetch_err:
                print(f"course_by_id failed for {raw_text2}: {fetch_err}; trying v2_new fallback")

            # Walk the course directly: subject -> topic -> class. This runs even
            # when course_by_id returns no data (some AppX portals like 12MTC do),
            # so the full tree is pulled instead of only the shallow folder API.
            # course_by_id above is a 429 guard / name probe only, never a gate.
            _cname = None
            if isinstance(r, dict):
                _data = r.get("data")
                if isinstance(_data, list) and _data and isinstance(_data[0], dict):
                    _cname = _data[0].get("course_name")
                elif isinstance(_data, dict):
                    _cname = _data.get("course_name")
            txtn = str(_cname or meta.get("name", raw_text2) or "Course")
            filename1 = ux.fname(app_name, txtn)

            # Walk with 429/5xx backoff. Tell apart "server wouldn't let us read"
            # (retry later) from "course genuinely has no subjects" (try folder API).
            walk_failed = False
            async with aiohttp.ClientSession() as session:
                async def _busy_card(_w, _i=_idx, _n=_bname):
                    try:
                        await panel.edit_text(ux.card(
                            "🎯 EXTRACTING",
                            f"⏳ {_i}/{total_n} · {_n}\n"
                            f"Server busy — retrying in {_w}s\n"
                            f"✅ {done_n} · ⏭ {skip_n} · ❌ {fail_n}"
                        ))
                    except Exception:
                        pass

                subs, _serr = await fetch_json(
                    session, f"{api_base}/get/allsubjectfrmlivecourseclass?courseid={raw_text2}&start=-1",
                    hdr1, on_wait=_busy_card)
                if subs is None:
                    walk_failed = True
                else:
                    with open(filename1, "w", encoding="utf-8") as f:
                        for subject in subs.get("data", []):
                            si = subject.get("subjectid")
                            sn = subject.get("subject_name")
                            tj, _terr = await fetch_json(session, f"{api_base}/get/alltopicfrmlivecourseclass?courseid={raw_text2}&subjectid={si}&start=-1", hdr1)
                            topics = sorted((tj or {}).get("data", []), key=lambda x: (x.get("topicid") or 0))
                            tasks = [handle_course(session, api_base, raw_text2, si, sn, t, hdr1) for t in topics]
                            all_data = await asyncio.gather(*tasks)
                            for data_lines in all_data:
                                if data_lines:
                                    f.writelines(data_lines)

            _has_content = (not walk_failed) and os.path.exists(filename1) and os.path.getsize(filename1) > 0
            _ok = False
            if _has_content:
                elapsed_time = time.time() - start_time
                caption = ux.card(
                    "🎯 COURSE EXTRACTED",
                    f"📚 {txtn} · {app_name}\n"
                    f"⌛ {elapsed_time:.1f}s · ❄️ {time_new}\n"
                    + ux.LINE + "\n"
                    f"🚀 Extracted by {ux.credit_link()}"
                )
                try:
                    await app.send_document(message.chat.id, filename1, caption=caption)
                    await app.send_document(PREMIUM_LOGS, filename1, caption=caption)
                    await _archive_txt(app, filename1, app_name, batch_name=txtn, batch_id=raw_text2)
                    _ok = True
                except Exception as e:
                    print(f"send error: {str(e)}")
                    _ok = bool(await _fallback_v2(raw_text2, meta, start_time))
                finally:
                    if os.path.exists(filename1):
                        try:
                            os.remove(filename1)
                        except OSError:
                            pass
            elif walk_failed:
                # The subject list couldn't be read (busy, or this portal doesn't
                # serve it). Folder courses like 12MTC 142 don't need it, so try the
                # paced folder walk before giving up; only then say "busy".
                if os.path.exists(filename1):
                    try: os.remove(filename1)
                    except OSError: pass
                print(f"subject list failed for {raw_text2}: {_serr}; trying folder walk")
                _ok = bool(await _fallback_v2(raw_text2, meta, start_time))
                if not _ok:
                    await message.reply_text(ux.card(
                        "🎯 EXTRACTING",
                        ux.fail(f"Couldn't read '{_bname}' right now — the app server is busy. Please try again shortly.")
                    ))
            else:
                # Valid but empty subject tree -> try the folder API once.
                if os.path.exists(filename1):
                    try: os.remove(filename1)
                    except OSError: pass
                _ok = bool(await _fallback_v2(raw_text2, meta, start_time))
                if not _ok:
                    await message.reply_text(ux.card(
                        "🎯 EXTRACTING",
                        ux.fail(f"Couldn't read '{_bname}' right now. Please try again shortly.")
                    ))

            if _ok:
                done_n += 1
                extracted_list.append((raw_text2, _bname))
            else:
                fail_n += 1
            await _panel_update(_idx, _bname)

        # Extraction loop finished (or was stopped): clear the active-process flag.
        if _up_globals is not None:
            _up_globals.processing_request = False
            _up_globals.cancel_requested = False

        try:
            await panel.delete()
        except Exception:
            pass

        _summary = ux.card(
            "🎯 COURSE EXTRACTED",
            f"{app_name}\n"
            f"✅ {done_n} done · ⏭ {skip_n} skip · ❌ {fail_n} fail\n"
            + ux.LINE + "\n"
            f"🚀 Extracted by {ux.credit_link()}\n"
            + ux.info("Send another ID · /done to finish · /logout to switch account")
        )
        if extracted_list:
            _blf = ux.fname(app_name, "Extracted")
            try:
                with open(_blf, "w", encoding="utf-8") as _bf:
                    for _bid, _bnm in extracted_list:
                        _bf.write(f"{_bid}  {_bnm}\n")
                await app.send_document(message.chat.id, _blf, caption=_summary)
            except Exception:
                await message.reply_text(_summary)
            finally:
                if os.path.exists(_blf):
                    try:
                        os.remove(_blf)
                    except OSError:
                        pass
        else:
            await message.reply_text(_summary)



