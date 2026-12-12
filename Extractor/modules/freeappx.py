import asyncio
import html
import json
import logging
import os
import re
import time
from base64 import b64decode
from datetime import datetime
from typing import Any, Dict, List, Optional

import aiohttp
from pyrogram import Client, filters
from pyrogram.types import Message

from Extractor import app
from config import PREMIUM_LOGS
import config
from Extractor.core import ux


def _is_paid_course(course: dict) -> bool:
    """True if the course list marks this course as paid (price > 0).

    Uses only the already-fetched course fields — no extra request. Guests
    can't extract paid courses (the server locks them), so these are skipped
    up front with a clear '🔒 Paid, needs login' note instead of attempted.
    """
    for key in ("price", "final_price"):
        raw = course.get(key)
        if raw in (None, "", "N/A"):
            continue
        try:
            if float(str(raw).replace(",", "").strip()) > 0:
                return True
        except (TypeError, ValueError):
            continue
    return bool(course.get("is_paid") in (1, "1", True))

try:
    from pyrogram.errors import ListenerTimeout
except ImportError:
    from asyncio import TimeoutError as ListenerTimeout

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import unpad
except ImportError:
    try:
        from Cryptodome.Cipher import AES
        from Cryptodome.Util.Padding import unpad
    except ImportError:
        AES = None
        unpad = None

try:
    import pytz
except ImportError:
    pytz = None

LOGGER = logging.getLogger("Extractor.freeappx")
join = config.join
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _now_ist_str() -> str:
    if pytz is not None:
        now = datetime.now(pytz.timezone("Asia/Kolkata"))
    else:
        now = datetime.now()
    return now.strftime("%d-%m-%Y %I:%M %p")


def _safe_filename(name: str, fallback: str = "course") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name or "")).strip(" ._")
    return cleaned[:80] or fallback


async def _safe_delete(msg: Optional[Message]) -> None:
    if msg is None:
        return
    try:
        await msg.delete()
    except Exception:
        pass


def _is_status_ok(res: Any) -> bool:
    if not isinstance(res, dict):
        return False
    status = res.get("status")
    return status == 200 or str(status) == "200"


def _normalize_appx_api_input(raw: str) -> Optional[str]:
    """Return normalized https://<host> URL if input is a URL or bare domain, else None (keyword search)."""
    text = (raw or "").strip()
    if not text:
        return None
    if text.startswith(("http://", "https://")):
        return "https://" + text.replace("https://", "").replace("http://", "").rstrip("/")
    if " " not in text and "." in text and not text.startswith("."):
        return "https://" + text.rstrip("/")
    return None


def appx_decrypt(enc: str) -> str:
    if not enc:
        return ""
    if str(enc).startswith(("http://", "https://")):
        return str(enc).strip()
    if AES is None or unpad is None:
        return ""
    raw = b64decode(str(enc).split(":")[0])
    if len(raw) == 0:
        return ""
    key = b"638udh3829162018"
    iv = b"fedcba9876543210"
    cipher = AES.new(key, AES.MODE_CBC, iv)
    plaintext = unpad(cipher.decrypt(raw), AES.block_size)
    return plaintext.decode("utf-8")


def _safe_appx_decrypt(enc: Any) -> str:
    if not enc:
        return ""
    text = str(enc).strip()
    if text.startswith(("http://", "https://")):
        return text
    try:
        return appx_decrypt(text)
    except Exception:
        return ""


def _decode_b64_key(raw: str) -> str:
    if not raw:
        return ""
    try:
        return b64decode(raw).decode("utf-8")
    except Exception:
        return raw


async def fetch_appx_html_to_json(
    session: aiohttp.ClientSession,
    url: str,
    headers: Optional[Dict[str, str]] = None,
    data: Any = None,
):
    timeout = aiohttp.ClientTimeout(total=30)
    try:
        if data:
            async with session.post(url, headers=headers, data=data, timeout=timeout) as response:
                text = await response.text(errors="replace")
        else:
            async with session.get(url, headers=headers, timeout=timeout) as response:
                text = await response.text(errors="replace")

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r'\{"status":', text, re.DOTALL)
            if not match:
                LOGGER.warning("freeappx non-JSON response from %s: %s", url, text[:180])
                return None
            json_str = text[match.start():]
            open_brace_count = 0
            close_brace_count = 0
            json_end = -1
            for i, char in enumerate(json_str):
                if char == "{":
                    open_brace_count += 1
                elif char == "}":
                    close_brace_count += 1
                if open_brace_count > 0 and open_brace_count == close_brace_count:
                    json_end = i + 1
                    break
            if json_end != -1:
                try:
                    return json.loads(json_str[:json_end])
                except json.JSONDecodeError:
                    LOGGER.warning("freeappx malformed trailing JSON from %s", url)
                    return None
            return None
    except Exception as e:
        LOGGER.warning("freeappx request error (%s): %s", url, e)
        return None


def _extract_item_pdfs(item: Dict[str, Any], title: str) -> List[str]:
    """Safely extract plain or encrypted pdf_link & pdf_link2 from an AppX item."""
    out: List[str] = []
    for link_field, enc_flag_field, key_field, label in (
        ("pdf_link", "is_pdf_encrypted", "pdf_encryption_key", "PDF"),
        ("pdf_link2", "is_pdf2_encrypted", "pdf2_encryption_key", "PDF2"),
    ):
        raw_pdf = item.get(link_field) or ""
        pdf_url = _safe_appx_decrypt(raw_pdf)
        if pdf_url and pdf_url.startswith(("http://", "https://")) and ".pdf" in pdf_url.lower():
            is_enc = str(item.get(enc_flag_field, 0)) == "1"
            key = _safe_appx_decrypt(item.get(key_field) or "") if is_enc else ""
            if key:
                out.append(f"{title} {label}:{pdf_url}*{key}\n")
            else:
                out.append(f"{title} {label}:{pdf_url}\n")
    return out


def _extract_appx_video_entries(data: dict, drm_data: Optional[list] = None) -> List[str]:
    """Extract real video/PDF entries from AppX fetchVideoDetailsById response data."""
    if not isinstance(data, dict) or not data:
        return []

    output: List[str] = []
    title = str(data.get("Title") or data.get("title") or "Untitled").replace(":", " ").replace("\n", " ").strip()
    video_added = False

    # 1. Direct download_link or file_link (standard AppX video URL)
    for field in ("download_link", "file_link", "video_link", "embed_url"):
        dl = data.get(field) or ""
        if dl:
            dvl = _safe_appx_decrypt(dl)
            if dvl.startswith(("http://", "https://")):
                output.append(f"{title}:{dvl}\n")
                video_added = True
                break

    # 2. Encrypted links array (path + optional key)
    if not video_added:
        for link in data.get("encrypted_links") or []:
            if not isinstance(link, dict):
                continue
            path_enc = link.get("path") or ""
            key_enc = link.get("key") or ""
            dec_path = _safe_appx_decrypt(path_enc)
            if dec_path.startswith(("http://", "https://")):
                if key_enc:
                    dec_key = _decode_b64_key(_safe_appx_decrypt(key_enc))
                    output.append(f"{title}:{dec_path}*{dec_key}\n" if dec_key else f"{title}:{dec_path}\n")
                else:
                    output.append(f"{title}:{dec_path}\n")
                video_added = True
                break

    # 3. MPD/DRM link fallback from get_mpd_drm_links
    if not video_added and drm_data and isinstance(drm_data, list):
        first = drm_data[0] if drm_data and isinstance(drm_data[0], dict) else {}
        path = _safe_appx_decrypt(first.get("path", ""))
        if path.startswith(("http://", "https://")):
            output.append(f"{title}:{path}\n")

    # 4. Attached PDFs (pdf_link & pdf_link2)
    output.extend(_extract_item_pdfs(data, title))
    return output


async def fetch_appx_video_id_details_v2(
    session, api, selected_batch_id, video_id, ytFlag, headers, folder_wise_course, user_id, fallback_item=None
):
    LOGGER.info("User ID: %s - Fetching video details for video ID: %s", user_id, video_id)
    try:
        res = await fetch_appx_html_to_json(
            session,
            f"{api}/get/fetchVideoDetailsById?course_id={selected_batch_id}&folder_wise_course={folder_wise_course}&ytflag={ytFlag}&video_id={video_id}",
            headers,
        )

        if res and isinstance(res, dict) and isinstance(res.get("data"), dict) and res["data"]:
            data = res["data"]
            drm_res = await fetch_appx_html_to_json(
                session,
                f"{api}/get/get_mpd_drm_links?videoid={video_id}&folder_wise_course={folder_wise_course}",
                headers,
            )
            drm_data = drm_res.get("data", []) if isinstance(drm_res, dict) else []
            entries = _extract_appx_video_entries(data, drm_data)
            if entries:
                return entries

        if isinstance(fallback_item, dict):
            fallback_entries = _extract_appx_video_entries(fallback_item)
            if fallback_entries:
                return fallback_entries

        status = res.get("status") if isinstance(res, dict) else "no-response"
        msg = (res.get("message") or res.get("msg") or "") if isinstance(res, dict) else ""
        LOGGER.warning(
            "freeappx locked/empty video details (course=%s, video=%s, status=%s, msg=%s)",
            selected_batch_id,
            video_id,
            status,
            msg,
        )
        return ["__LOCKED__\n"]

    except Exception as e:
        LOGGER.error("freeappx error fetching video details (course=%s, video=%s): %s", selected_batch_id, video_id, e)
        return ["__LOCKED__\n"]


async def fetch_appx_folder_contents_v2(session, api, selected_batch_id, folder_id, headers, folder_wise_course, user_id):
    LOGGER.info("User ID: %s - Fetching folder contents for folder ID: %s", user_id, folder_id)
    try:
        res = await fetch_appx_html_to_json(
            session,
            f"{api}/get/folder_contentsv2?course_id={selected_batch_id}&parent_id={folder_id}",
            headers,
        )
        tasks = []
        output = []

        data = res.get("data") if isinstance(res, dict) else None
        if isinstance(data, list):
            for item in data:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("Title") or item.get("title") or "Untitled").replace(":", " ").replace("\n", " ").strip()
                video_id = item.get("id")
                ytFlag = item.get("ytFlag", 0)
                material_type = str(item.get("material_type") or "").upper()

                if material_type == "VIDEO":
                    if video_id is not None:
                        tasks.append(
                            fetch_appx_video_id_details_v2(
                                session, api, selected_batch_id, video_id, ytFlag, headers, folder_wise_course, user_id, fallback_item=item
                            )
                        )
                elif material_type in ("PDF", "TEST", "NOTES"):
                    output.extend(_extract_item_pdfs(item, title))
                elif material_type == "IMAGE":
                    thumbnail = item.get("thumbnail") or item.get("file_link")
                    if thumbnail and str(thumbnail).startswith(("http://", "https://")):
                        output.append(f"{title} IMAGE:{thumbnail}\n")
                elif material_type == "FOLDER":
                    sub_id = item.get("id")
                    if sub_id is not None:
                        folder_results = await fetch_appx_folder_contents_v2(
                            session, api, selected_batch_id, sub_id, headers, folder_wise_course, user_id
                        )
                        if folder_results:
                            output.extend(folder_results)

        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for r in results:
                if isinstance(r, list):
                    output.extend(r)

        return output
    except Exception as e:
        LOGGER.error(
            "User ID: %s - Error fetching folder contents for Course_id: %s, Folder_id: %s. Error: %s",
            user_id,
            selected_batch_id,
            folder_id,
            e,
        )
        return []


async def fetch_appx_video_id_details_v3(
    session, api, selected_batch_id, video_id, ytFlag, headers, user_id, fallback_item=None
):
    LOGGER.info("User ID: %s - Fetching video details V3 for video ID: %s", user_id, video_id)
    try:
        res = await fetch_appx_html_to_json(
            session,
            f"{api}/get/fetchVideoDetailsById?course_id={selected_batch_id}&folder_wise_course=0&ytflag={ytFlag}&video_id={video_id}",
            headers,
        )

        if res and isinstance(res, dict) and isinstance(res.get("data"), dict) and res["data"]:
            data = res["data"]
            drm_res = await fetch_appx_html_to_json(
                session,
                f"{api}/get/get_mpd_drm_links?folder_wise_course=0&videoid={video_id}",
                headers,
            )
            drm_data = drm_res.get("data", []) if isinstance(drm_res, dict) else []
            entries = _extract_appx_video_entries(data, drm_data)
            if entries:
                return entries

        if isinstance(fallback_item, dict):
            fallback_entries = _extract_appx_video_entries(fallback_item)
            if fallback_entries:
                return fallback_entries

        status = res.get("status") if isinstance(res, dict) else "no-response"
        msg = (res.get("message") or res.get("msg") or "") if isinstance(res, dict) else ""
        LOGGER.warning(
            "freeappx V3 locked/empty video details (course=%s, video=%s, status=%s, msg=%s)",
            selected_batch_id,
            video_id,
            status,
            msg,
        )
        return ["__LOCKED__\n"]

    except Exception as e:
        LOGGER.error("freeappx V3 error fetching video details (course=%s, video=%s): %s", selected_batch_id, video_id, e)
        return ["__LOCKED__\n"]


def find_appx_matching_apis(search_api: List[str], appxapis_file: str = "appxapis.json") -> List[Dict[str, Any]]:
    matched_apis: List[Dict[str, Any]] = []
    candidate_path = appxapis_file
    if not os.path.exists(candidate_path):
        repo_path = os.path.join(_REPO_ROOT, os.path.basename(appxapis_file))
        if os.path.exists(repo_path):
            candidate_path = repo_path

    try:
        with open(candidate_path, "r", encoding="utf-8") as f:
            api_data = json.load(f)
    except FileNotFoundError:
        LOGGER.error("Could not find AppX API registry: %s", candidate_path)
        return matched_apis
    except json.JSONDecodeError:
        LOGGER.error("Invalid JSON format in AppX API registry: %s", candidate_path)
        return matched_apis

    terms = [t.strip().lower() for t in (search_api or []) if t and t.strip()]
    if not terms:
        return matched_apis

    # Prefer items matching ALL terms first; fall back to ANY term
    exact_matches = []
    partial_matches = []
    for item in api_data:
        if not isinstance(item, dict):
            continue
        haystack = f"{item.get('name', '')} {item.get('api', '')}".lower()
        if all(term in haystack for term in terms):
            exact_matches.append(item)
        elif any(term in haystack for term in terms):
            partial_matches.append(item)

    matched_apis = exact_matches if exact_matches else partial_matches

    unique_apis: List[Dict[str, Any]] = []
    seen_apis: set[str] = set()
    for item in matched_apis:
        api_val = str(item.get("api") or "").strip()
        if api_val and api_val not in seen_apis:
            unique_apis.append(item)
            seen_apis.add(api_val)
    return unique_apis


def _dedupe_courses(course_lists: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    seen_ids: set = set()
    merged: List[Dict[str, Any]] = []
    for clist in course_lists:
        if not isinstance(clist, list):
            continue
        for c in clist:
            if not isinstance(c, dict):
                continue
            cid = str(c.get("id") or c.get("course_name") or len(merged))
            if cid not in seen_ids:
                seen_ids.add(cid)
                merged.append(c)
    return merged


async def _fetch_public_courses(
    session: aiohttp.ClientSession,
    api: str,
    headers: Dict[str, str],
) -> List[Dict[str, Any]]:
    endpoints = (
        f"{api}/get/courselist?start=-1",
        f"{api}/get/courselistnewv2?start=-1",
        f"{api}/get/courselist",
        f"{api}/get/courselistnewv2",
    )
    collected: List[List[Dict[str, Any]]] = []
    for url in endpoints[:2]:
        res = await fetch_appx_html_to_json(session, url, headers)
        if _is_status_ok(res) and isinstance(res.get("data"), list) and res["data"]:
            collected.append(res["data"])
    if not collected:
        for url in endpoints[2:]:
            res = await fetch_appx_html_to_json(session, url, headers)
            if _is_status_ok(res) and isinstance(res.get("data"), list) and res["data"]:
                collected.append(res["data"])
    return _dedupe_courses(collected)


async def process_folder_wise_course_0(session, api, selected_batch_id, headers, user_id):
    LOGGER.info("User ID: %s - Processing folder-wise course 0", user_id)
    res = await fetch_appx_html_to_json(
        session, f"{api}/get/allsubjectfrmlivecourseclass?courseid={selected_batch_id}&start=-1", headers
    )
    all_outputs: List[str] = []
    tasks = []

    subjects = res.get("data") if isinstance(res, dict) else None
    if isinstance(subjects, list):
        for subject in subjects:
            if not isinstance(subject, dict):
                continue
            subjectid = subject.get("subjectid")
            if subjectid is None:
                continue

            res2 = await fetch_appx_html_to_json(
                session,
                f"{api}/get/alltopicfrmlivecourseclass?courseid={selected_batch_id}&subjectid={subjectid}&start=-1",
                headers,
            )
            topics = res2.get("data") if isinstance(res2, dict) else None
            if not isinstance(topics, list):
                continue

            for topic in topics:
                if not isinstance(topic, dict):
                    continue
                topicid = topic.get("topicid")
                if topicid is None:
                    continue

                res3 = await fetch_appx_html_to_json(
                    session,
                    f"{api}/get/livecourseclassbycoursesubtopconceptapiv3?topicid={topicid}&start=-1&courseid={selected_batch_id}&subjectid={subjectid}",
                    headers,
                )
                data = res3.get("data") if isinstance(res3, dict) else None
                if not isinstance(data, list):
                    continue

                for item in data:
                    if not isinstance(item, dict):
                        continue
                    title = str(item.get("Title") or item.get("title") or "Untitled").replace(":", " ").replace("\n", " ").strip()
                    video_id = item.get("id")
                    ytFlag = item.get("ytFlag", 0)
                    material_type = str(item.get("material_type") or "").upper()

                    if material_type in ("PDF", "TEST", "NOTES"):
                        all_outputs.extend(_extract_item_pdfs(item, title))
                    elif material_type == "IMAGE":
                        thumbnail = item.get("thumbnail") or item.get("file_link")
                        if thumbnail and str(thumbnail).startswith(("http://", "https://")):
                            all_outputs.append(f"{title} IMAGE:{thumbnail}\n")
                    elif material_type == "VIDEO":
                        if selected_batch_id is not None and video_id is not None:
                            tasks.append(
                                fetch_appx_video_id_details_v3(
                                    session, api, selected_batch_id, video_id, ytFlag, headers, user_id, fallback_item=item
                                )
                            )

    if tasks:
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for r in results:
            if isinstance(r, list):
                all_outputs.extend(r)

    return all_outputs


async def process_folder_wise_course_1(session, api, selected_batch_id, headers, user_id):
    LOGGER.info("User ID: %s - Processing folder-wise course 1", user_id)
    res = await fetch_appx_html_to_json(
        session, f"{api}/get/folder_contentsv2?course_id={selected_batch_id}&parent_id=-1", headers
    )
    all_outputs: List[str] = []
    tasks = []

    data = res.get("data") if isinstance(res, dict) else None
    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict):
                continue
            title = str(item.get("Title") or item.get("title") or "Untitled").replace(":", " ").replace("\n", " ").strip()
            video_id = item.get("id")
            ytFlag = item.get("ytFlag", 0)
            material_type = str(item.get("material_type") or "").upper()

            if material_type in ("PDF", "TEST", "NOTES"):
                all_outputs.extend(_extract_item_pdfs(item, title))
            elif material_type == "IMAGE":
                thumbnail = item.get("thumbnail") or item.get("file_link")
                if thumbnail and str(thumbnail).startswith(("http://", "https://")):
                    all_outputs.append(f"{title} IMAGE:{thumbnail}\n")
            elif material_type == "VIDEO":
                if video_id is not None:
                    tasks.append(
                        fetch_appx_video_id_details_v2(
                            session, api, selected_batch_id, video_id, ytFlag, headers, 1, user_id, fallback_item=item
                        )
                    )
            elif material_type == "FOLDER":
                sub_id = item.get("id")
                if sub_id is not None:
                    tasks.append(
                        fetch_appx_folder_contents_v2(session, api, selected_batch_id, sub_id, headers, 1, user_id)
                    )

    if tasks:
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for r in results:
            if isinstance(r, list):
                all_outputs.extend(r)

    return all_outputs


async def process_appxwp(bot: Client, m: Message, user_id: int):
    connector = aiohttp.TCPConnector(limit=100)
    timeout = aiohttp.ClientTimeout(total=30)

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        editable = None
        try:
            editable = await m.reply_text(
                "**🔮 AppX (Without Login)**\n\n"
                "Enter **App Name** (to search) or **App API Domain/URL** (e.g. `minutes12toclatapi.classx.co.in`):"
            )

            try:
                input1 = await bot.listen(chat_id=m.chat.id, filters=filters.user(user_id), timeout=120)
                raw_api_input = (input1.text or "").strip()
                await _safe_delete(input1)
            except (ListenerTimeout, asyncio.TimeoutError):
                await editable.edit("⏱️ **Timeout!** You took too long to respond.")
                return
            except Exception as exc:
                LOGGER.exception("freeappx error listening for app/api: %s", exc)
                await editable.edit(ux.fail("Something went wrong reading your input. Please try again."))
                return

            if not raw_api_input:
                await editable.edit("❌ **Empty input.** Please enter an App name or API domain.")
                return

            normalized_api = _normalize_appx_api_input(raw_api_input)
            if normalized_api is None:
                search_terms = [term.strip() for term in raw_api_input.split() if term.strip()]
                matches = find_appx_matching_apis(search_terms)

                if not matches:
                    await editable.edit(
                        f"❌ **No AppX matches found for `{raw_api_input}`.**\n\n"
                        "Try a shorter/exact app name, or paste the AppX API domain directly (e.g. `xyzapi.classx.co.in`)."
                    )
                    return

                display_matches = matches[:35]
                lines = [
                    f"{cnt + 1}. {item.get('name', 'App')}: {item.get('api', '')}"
                    for cnt, item in enumerate(display_matches)
                ]
                text = "\n".join(lines)
                extra_note = (
                    f"\n\nℹ️ Showing first `35` of `{len(matches)}` matches. Type a more specific name if not listed."
                    if len(matches) > 35
                    else ""
                )
                await editable.edit(f"Send index number of the App:\n\n{text[:3400]}{extra_note}")

                try:
                    input2 = await bot.listen(chat_id=m.chat.id, filters=filters.user(user_id), timeout=120)
                    raw_text2 = (input2.text or "").strip()
                    await _safe_delete(input2)
                except (ListenerTimeout, asyncio.TimeoutError):
                    await editable.edit("⏱️ **Timeout!** You took too long to respond.")
                    return

                if raw_text2.isdigit() and 1 <= int(raw_text2) <= len(display_matches):
                    item = display_matches[int(raw_text2) - 1]
                    api = _normalize_appx_api_input(str(item.get("api", ""))) or str(item.get("api", "")).rstrip("/")
                    selected_app_name = str(item.get("name") or api)
                else:
                    await editable.edit("❌ **Error:** Wrong Index Number.")
                    return
            else:
                api = normalized_api
                selected_app_name = api

            public_headers = {
                "User-Agent": "okhttp/4.9.1",
                "Accept-Encoding": "gzip, deflate",
                "client-service": "Appx",
                "auth-key": "appxapi",
                "user_app_category": "",
                "language": "en",
                "device_type": "ANDROID",
                "source": "website",
            }

            await editable.edit(f"🔍 Fetching public courses list from `{selected_app_name}`...")
            courses = await _fetch_public_courses(session, api, public_headers)

            if not courses:
                await editable.edit(
                    f"❌ **No public courses found on `{selected_app_name}`.**\n\n"
                    "This AppX server may require login or use a different API URL. "
                    "Try **🔑 Login Extractors → AppX (v3)**."
                )
                return

            lines = []
            for cnt, course in enumerate(courses):
                name = str(course.get("course_name") or course.get("title") or "Untitled").strip()
                tag = "🔒 Paid, needs login" if _is_paid_course(course) else "Free"
                lines.append(f"{cnt + 1}. {name} — {tag}")
            text = "\n".join(lines) + "\n"

            use_doc_list = len(courses) > 40 or len(text) > 3200
            msg = None

            if use_doc_list:
                course_details = f"{user_id}_paid_course_details.txt"
                with open(course_details, "w", encoding="utf-8") as f:
                    f.write(text)

                caption = (
                    f"🎓 <b>COURSES LIST</b> 🎓\n\n"
                    f"📱 <b>APP:</b> {html.escape(selected_app_name)}\n"
                    f"📚 <b>TOTAL COURSES:</b> {len(courses)}\n"
                    f"📅 <b>DATE:</b> {_now_ist_str()} IST\n\n"
                    f"{ux.credit_link()}\n\n"
                    "Send the index number to extract course"
                )

                await _safe_delete(editable)
                editable = None
                try:
                    msg = await m.reply_document(
                        document=course_details,
                        caption=caption,
                        file_name="course_details.txt",
                    )
                finally:
                    try:
                        os.remove(course_details)
                    except OSError:
                        pass

                try:
                    input5 = await bot.listen(chat_id=m.chat.id, filters=filters.user(user_id), timeout=120)
                    raw_text5 = (input5.text or "").strip()
                    await _safe_delete(input5)
                except (ListenerTimeout, asyncio.TimeoutError):
                    if msg:
                        try:
                            await msg.edit("❌ <b>Timeout!</b>\n\nYou took too long to respond.")
                        except Exception:
                            pass
                    return
            else:
                await editable.edit(
                    f"📚 <b>Available Courses ({len(courses)})</b>\n\n{html.escape(text)}\nSend index number of the course to extract."
                )
                try:
                    input5 = await bot.listen(chat_id=m.chat.id, filters=filters.user(user_id), timeout=120)
                    raw_text5 = (input5.text or "").strip()
                    await _safe_delete(input5)
                except (ListenerTimeout, asyncio.TimeoutError):
                    await editable.edit("❌ <b>Timeout!</b>\n\nYou took too long to respond.")
                    return

            if raw_text5.isdigit() and 1 <= int(raw_text5) <= len(courses):
                course = courses[int(raw_text5) - 1]
                if _is_paid_course(course):
                    paid_name = str(course.get("course_name") or course.get("title") or "Course")
                    note = ux.card(
                        "🔒 PAID COURSE",
                        f"<b>{html.escape(paid_name)}</b> needs a login, so its videos can't be "
                        "fetched without an account.\n"
                        "Use 📥 TXT Downloader → 🔑 Login Extractors → AppX (v3) to log in and extract it.\n\n"
                        f"{ux.credit_link()}"
                    )
                    target = msg if use_doc_list else editable
                    if target:
                        try:
                            await target.edit(note)
                        except Exception:
                            await m.reply_text(note)
                    else:
                        await m.reply_text(note)
                    return
                selected_batch_id = course.get("id")
                selected_batch_name = str(course.get("course_name") or course.get("title") or "Course")
                folder_wise_str = str(course.get("folder_wise_course", "")).strip()
                clean_batch_name = _safe_filename(selected_batch_name, fallback="course")
                clean_file_name = f"{user_id}_{clean_batch_name}"
            else:
                target = msg if use_doc_list else editable
                if target:
                    try:
                        await target.edit("❌ <b>Invalid Input!</b>\n\nPlease send a valid index number from the list.")
                    except Exception:
                        await m.reply_text("❌ **Invalid Input!** Please send a valid index number from the list.")
                return

            status_msg = await m.reply_text(
                "🔄 <b>Processing Course</b>\n"
                f"└─ Current: <code>{html.escape(selected_batch_name)}</code>"
            )

            start_time = time.time()
            content_headers = {
                "Client-Service": "Appx",
                "Auth-Key": "appxapi",
                "source": "website",
                "User-Agent": "okhttp/4.9.1",
            }

            all_outputs: List[str] = []
            if folder_wise_str == "0":
                LOGGER.info("User ID: %s - Processing as non-folder-wise (folder_wise_course = 0)", user_id)
                all_outputs = await process_folder_wise_course_0(session, api, selected_batch_id, content_headers, user_id)
            elif folder_wise_str == "1":
                LOGGER.info("User ID: %s - Processing as folder-wise (folder_wise_course = 1)", user_id)
                all_outputs = await process_folder_wise_course_1(session, api, selected_batch_id, content_headers, user_id)
            else:
                LOGGER.info("User ID: %s - folder_wise_course=%r; trying both methods.", user_id, folder_wise_str)
                all_outputs.extend(await process_folder_wise_course_0(session, api, selected_batch_id, content_headers, user_id))
                all_outputs.extend(await process_folder_wise_course_1(session, api, selected_batch_id, content_headers, user_id))

            locked_count = sum(1 for line in all_outputs if line.startswith("__LOCKED__"))
            valid_outputs = [
                line for line in all_outputs
                if line and not line.startswith(("__LOCKED__", "Did Not Found", "User ID:")) and "http" in line
            ]

            if valid_outputs:
                txt_path = f"{clean_file_name}.txt"
                with open(txt_path, "w", encoding="utf-8") as f:
                    for output_line in valid_outputs:
                        f.write(output_line)

                elapsed = time.time() - start_time
                mins, secs = int(elapsed // 60), int(elapsed % 60)
                if mins == 0:
                    formatted_time = f"{elapsed:.2f} seconds" if secs < 1 else f"{secs} seconds"
                else:
                    formatted_time = f"{mins} minutes {secs} seconds"

                pdf_count = sum(
                    1 for line in valid_outputs
                    if ".pdf" in line.lower() or "PDF:" in line or "PDF2:" in line
                )
                image_count = sum(
                    1 for line in valid_outputs
                    if line.lower().endswith((".jpg\n", ".jpeg\n", ".png\n", ".webp\n")) or "IMAGE:" in line
                )
                video_count = max(0, len(valid_outputs) - pdf_count - image_count)
                drm_count = sum(1 for line in valid_outputs if "*" in line)
                total_links = len(valid_outputs)

                me_username = "Bot"
                try:
                    me = await app.get_me()
                    me_username = me.username or "Bot"
                except Exception:
                    pass

                caption = (
                    f"🎓 <b>COURSE EXTRACTED</b> 🎓\n\n"
                    f"📱 <b>APP:</b> {html.escape(selected_app_name)}\n"
                    f"📚 <b>BATCH:</b> {html.escape(selected_batch_name)}\n"
                    f"⏱ <b>EXTRACTION TIME:</b> {formatted_time}\n"
                    f"📅 <b>DATE:</b> {_now_ist_str()} IST\n\n"
                    f"📊 <b>CONTENT STATS</b>\n"
                    f"├─ 📁 Total Links: {total_links}\n"
                    f"├─ 🎬 Videos: {video_count}\n"
                    f"├─ 📄 PDFs: {pdf_count}\n"
                    f"├─ 🖼 Images: {image_count}\n"
                    f"├─ 🔐 Protected: {drm_count}\n"
                    f"└─ 🔒 Locked/Skipped: {locked_count}\n\n"
                    f"🚀 <b>Extracted by</b>: {ux.credit_link()}\n"
                )

                try:
                    await _safe_delete(msg if use_doc_list else editable)
                    await _safe_delete(status_msg)
                    await m.reply_document(
                        document=txt_path,
                        caption=caption,
                        file_name=ux.fname("CLAT OWNER", selected_batch_name),
                    )
                    if PREMIUM_LOGS:
                        try:
                            await app.send_document(
                                chat_id=PREMIUM_LOGS,
                                document=txt_path,
                                caption=caption,
                                file_name=ux.fname("CLAT OWNER", selected_batch_name),
                            )
                        except Exception as le:
                            LOGGER.warning("Skipping PREMIUM_LOGS send in freeappx: %s", le)
                except Exception as e:
                    LOGGER.exception("Error sending document in freeappx: %s", e)
                    await m.reply_text(ux.fail("Couldn't send the file. Please try again."))
                finally:
                    if os.path.exists(txt_path):
                        try:
                            os.remove(txt_path)
                        except OSError:
                            pass
            elif locked_count > 0:
                await _safe_delete(status_msg)
                await m.reply_text(ux.card(
                    "🔒 NOTHING TO EXTRACT",
                    f"No playable links in <b>{html.escape(selected_batch_name)}</b>.\n"
                    f"Locked / login-only items: {locked_count}\n\n"
                    "This batch's videos need a login, so the server doesn't serve them to a guest.\n"
                    "Use 📥 TXT Downloader → 🔑 Login Extractors → AppX (v3) to log in and extract it.\n\n"
                    f"{ux.credit_link()}"
                ))
            else:
                await _safe_delete(status_msg)
                await m.reply_text(ux.card(
                    "ℹ️ NO FREE CONTENT",
                    f"No guest-accessible content found in <b>{html.escape(selected_batch_name)}</b>.\n"
                    "If this is a paid batch, use 📥 TXT Downloader → 🔑 Login Extractors → AppX (v3) "
                    "to log in and try.\n\n"
                    f"{ux.credit_link()}"
                ))

        except Exception as e:
            LOGGER.exception("Error in process_appxwp: %s", e)
            error_msg = ux.fail("AppX (No Login) ran into a problem. Please try again.")
            if editable:
                try:
                    await editable.edit(error_msg)
                except Exception:
                    await m.reply_text(error_msg)
            else:
                await m.reply_text(error_msg)


@app.on_message(filters.command(["appxwp", "freeappx"]) & filters.private)
async def appxwp_command(client: Client, message: Message):
    user_id = message.from_user.id if message.from_user else message.chat.id
    _interactive_set = None
    try:
        from Extractor.modules.uploader_hub import _active_interactive_chats as _interactive_set
        _interactive_set.add(message.chat.id)
    except Exception:
        _interactive_set = None
    try:
        await process_appxwp(client, message, user_id)
    finally:
        if _interactive_set is not None:
            _interactive_set.discard(message.chat.id)
