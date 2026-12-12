import asyncio
import html
import logging
import os
import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import aiohttp
from pyrogram import Client, filters
from pyrogram.types import Message

from Extractor import app
from Extractor.core import ux
from config import PREMIUM_LOGS
import config

try:
    from pyrogram.errors import ListenerTimeout
except ImportError:
    from asyncio import TimeoutError as ListenerTimeout

try:
    import pytz
except ImportError:
    pytz = None

LOGGER = logging.getLogger("Extractor.freecp")
join = config.join


def _now_ist_str() -> str:
    if pytz is not None:
        now = datetime.now(pytz.timezone("Asia/Kolkata"))
    else:
        now = datetime.now()
    return now.strftime("%d-%m-%Y %I:%M %p")


def _safe_filename(name: str, fallback: str = "batch") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name or "")).strip(" ._")
    return (cleaned[:80] or fallback)


def _course_price(course: Dict[str, Any]) -> float:
    """Best-effort numeric price from the fields ClassPlus already returned."""
    for key in ("finalPrice", "price"):
        val = course.get(key)
        if val in (None, "", "N/A"):
            continue
        try:
            return float(str(val).replace(",", "").strip())
        except (TypeError, ValueError):
            continue
    return 0.0


def _is_paid_course(course: Dict[str, Any]) -> bool:
    """A course the app lists as paid: a guest cannot extract it, so skip it up front.

    Uses only fields already present in the preview response; fetches nothing new.
    """
    if _course_price(course) > 0:
        return True
    return bool(course.get("isPaid") or course.get("is_paid"))


def _normalize_org_code(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if "://" in text:
        parsed = urlparse(text)
        host = (parsed.netloc or "").strip().lower()
    else:
        host = text.split("/")[0].strip().lower()
    if host.endswith(".courses.store"):
        host = host[: -len(".courses.store")]
    host = re.sub(r"[^a-z0-9_-]", "", host)
    return host


async def _safe_delete(msg: Optional[Message]) -> None:
    if msg is None:
        return
    try:
        await msg.delete()
    except Exception:
        pass


async def download_thumbnail(session: aiohttp.ClientSession, url: str) -> Optional[str]:
    try:
        thumb_path = f"thumb_{int(time.time())}.jpg"
        timeout = aiohttp.ClientTimeout(total=30)
        async with session.get(url, timeout=timeout) as response:
            if response.status == 200:
                with open(thumb_path, "wb") as f:
                    f.write(await response.read())
                return thumb_path
            return None
    except Exception as e:
        LOGGER.warning("Error downloading thumbnail: %s", e)
        return None


def create_html_file(file_name: str, batch_name: str, contents: str) -> None:
    tbody = ""
    for part in contents.split("\n"):
        if not part.strip():
            continue
        split_part = [item.strip() for item in part.split(":", 1)]
        text = html.escape(split_part[0] if split_part[0] else "Untitled")
        url = split_part[1].strip() if len(split_part) > 1 and split_part[1].strip() else ""
        safe_url = html.escape(url, quote=True)
        link_html = f'<a href="{safe_url}" target="_blank">{safe_url}</a>' if safe_url else "No URL"
        tbody += f"<tr><td>{text}</td><td>{link_html}</td></tr>"

    with open("Extractor/core/template.html", "r", encoding="utf-8") as fp:
        file_content = fp.read()
    title = html.escape(batch_name.strip())
    with open(file_name, "w", encoding="utf-8") as fp:
        fp.write(file_content.replace("{{tbody_content}}", tbody).replace("{{batch_name}}", title))


def _extract_hash_from_html(html_text: str) -> Optional[str]:
    if not html_text:
        return None
    for pattern in (
        r'"hash"\s*:\s*"([^"]+)"',
        r'\\"hash\\"\s*:\s*\\"([^\\"]+)\\"',
        r'"orgHash"\s*:\s*"([^"]+)"',
    ):
        match = re.search(pattern, html_text)
        if match and match.group(1):
            return match.group(1).strip()
    return None


async def _resolve_org_hash(
    session: aiohttp.ClientSession,
    org_code: str,
    api_headers: Dict[str, str],
) -> Tuple[Optional[str], Optional[str]]:
    """Resolve ClassPlus public org preview hash via official org API with storefront HTML fallback."""
    timeout = aiohttp.ClientTimeout(total=25)

    # 1. Public ClassPlus org lookup endpoint
    try:
        async with session.get(
            f"https://api.classplusapp.com/v2/orgs/{org_code}",
            headers=api_headers,
            timeout=timeout,
        ) as resp:
            if resp.status == 200:
                payload = await resp.json(content_type=None)
                data = payload.get("data") if isinstance(payload, dict) else None
                if isinstance(data, dict):
                    org_hash = data.get("hash") or data.get("orgHash")
                    org_name = data.get("orgName") or data.get("name")
                    if org_hash:
                        return str(org_hash), (str(org_name) if org_name else None)
    except Exception as exc:
        LOGGER.warning("freecp org API lookup failed for %s: %s", org_code, exc)

    # 2. Fallback: public storefront HTML (use gzip/deflate only — avoid br/zstd decode failures on Termux)
    store_headers = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Encoding": "gzip, deflate",
        "Accept-Language": "en-US,en;q=0.9",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        ),
    }
    try:
        async with session.get(
            f"https://{org_code}.courses.store",
            headers=store_headers,
            timeout=timeout,
        ) as resp:
            if resp.status == 200:
                html_text = await resp.text(errors="replace")
                org_hash = _extract_hash_from_html(html_text)
                if org_hash:
                    return org_hash, None
    except Exception as exc:
        LOGGER.warning("freecp storefront lookup failed for %s: %s", org_code, exc)

    return None, None


def _select_courses(courses: List[Dict[str, Any]], raw_input: str) -> List[Tuple[str, Dict[str, Any]]]:
    """Parse user selection: single index, '&'-separated indices, 'all', or batch name substring."""
    raw = (raw_input or "").strip()
    if not raw or not courses:
        return []

    if raw.lower() == "all":
        return [(str(i + 1), c) for i, c in enumerate(courses)]

    tokens = [part.strip() for part in raw.split("&") if part.strip()]
    selected: List[Tuple[str, Dict[str, Any]]] = []
    seen_ids: set = set()

    for tok in tokens:
        if tok.isdigit():
            idx = int(tok)
            if 1 <= idx <= len(courses):
                c = courses[idx - 1]
                cid = c.get("id", idx)
                if cid not in seen_ids:
                    seen_ids.add(cid)
                    selected.append((str(idx), c))
        else:
            needle = tok.lower()
            for i, c in enumerate(courses):
                cname = str(c.get("name", "")).lower()
                if needle in cname:
                    cid = c.get("id", i + 1)
                    if cid not in seen_ids:
                        seen_ids.add(cid)
                        selected.append((str(i + 1), c))
    return selected


def _classify_public_url(url_val: str) -> str:
    lower = url_val.lower().split("?", 1)[0]
    if lower.endswith(".pdf"):
        return "pdf"
    if lower.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
        return "image"
    return "video"


async def get_cpwp_course_content(
    session: aiohttp.ClientSession,
    headers: Dict[str, str],
    batch_token: str,
    folder_id: int = 0,
    limit: int = 1000,
    retry_count: int = 0,
) -> Tuple[List[str], int, int, int, int]:
    """Recursively collect public/preview course content from ClassPlus preview API.

    Returns (results, video_count, pdf_count, image_count, locked_count).
    """
    MAX_RETRIES = 2
    fetched_urls: set[str] = set()
    results: List[str] = []
    video_count = 0
    pdf_count = 0
    image_count = 0
    locked_count = 0
    folder_tasks: List[Tuple[Any, asyncio.Task]] = []

    try:
        content_api = f"https://api.classplusapp.com/v2/course/preview/content/list/{batch_token}"
        params = {"folderId": folder_id, "limit": limit}
        timeout = aiohttp.ClientTimeout(total=30)

        async with session.get(content_api, params=params, headers=headers, timeout=timeout) as res:
            if res.status != 200:
                body = await res.text(errors="replace")
                LOGGER.warning(
                    "freecp preview content list HTTP %s (folder=%s): %s",
                    res.status,
                    folder_id,
                    body[:200],
                )
                return [], 0, 0, 0, 0

            res_json = await res.json(content_type=None)
            contents = res_json.get("data") if isinstance(res_json, dict) else None
            if not isinstance(contents, list):
                return [], 0, 0, 0, 0

            for content in contents:
                if not isinstance(content, dict):
                    continue
                if content.get("contentType") == 1:
                    sub_id = content.get("id")
                    if sub_id is not None:
                        folder_task = asyncio.create_task(
                            get_cpwp_course_content(session, headers, batch_token, sub_id, limit=limit, retry_count=0)
                        )
                        folder_tasks.append((sub_id, folder_task))
                    continue

                name = str(content.get("name") or "Untitled").replace(":", " ").replace("\n", " ").strip()
                raw_url = str(content.get("url") or "").strip()

                if raw_url.startswith(("http://", "https://")):
                    if raw_url not in fetched_urls:
                        fetched_urls.add(raw_url)
                        results.append(f"{name}:{raw_url}\n")
                        kind = _classify_public_url(raw_url)
                        if kind == "pdf":
                            pdf_count += 1
                        elif kind == "image":
                            image_count += 1
                        else:
                            video_count += 1
                else:
                    # Paid / locked item where ClassPlus preview API intentionally omits the content URL
                    locked_count += 1

    except (asyncio.TimeoutError, aiohttp.ClientError) as e:
        LOGGER.warning("freecp network error for folder %s: %s", folder_id, e)
        if retry_count < MAX_RETRIES:
            await asyncio.sleep(2 ** retry_count)
            return await get_cpwp_course_content(session, headers, batch_token, folder_id, limit, retry_count + 1)
        return [], 0, 0, 0, 0
    except Exception as e:
        LOGGER.exception("freecp unexpected error in folder %s: %s", folder_id, e)
        return [], 0, 0, 0, 0

    if folder_tasks:
        try:
            folder_results = await asyncio.wait_for(
                asyncio.gather(*(task for _, task in folder_tasks), return_exceptions=True),
                timeout=90,
            )
            for (sub_id, _), f_res in zip(folder_tasks, folder_results):
                if isinstance(f_res, Exception):
                    LOGGER.warning("freecp sub-folder %s failed: %s", sub_id, f_res)
                    continue
                nested_results, n_vid, n_pdf, n_img, n_locked = f_res
                if nested_results:
                    results.extend(nested_results)
                video_count += n_vid
                pdf_count += n_pdf
                image_count += n_img
                locked_count += n_locked
        except asyncio.TimeoutError:
            LOGGER.warning("freecp timed out gathering sub-folders for folder %s", folder_id)

    return results, video_count, pdf_count, image_count, locked_count


async def process_cpwp(bot: Client, m: Message, user_id: int):
    CHANNEL_ID = config.CHANNEL_ID

    headers = {
        "accept-encoding": "gzip, deflate",
        "accept-language": "EN",
        "api-version": "35",
        "app-version": "1.4.73.2",
        "build-number": "35",
        "connection": "Keep-Alive",
        "content-type": "application/json",
        "device-details": "Xiaomi_Redmi 7_SDK-32",
        "device-id": "c28d3cb16bbdac01",
        "region": "IN",
        "user-agent": "Mobile-Android",
    }

    connector = aiohttp.TCPConnector(limit=100)
    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        editable = None
        try:
            try:
                user = await bot.get_users(user_id)
                user_name = user.first_name or "User"
                if user.last_name:
                    user_name += f" {user.last_name}"
                mention = f'<a href="tg://user?id={user_id}">{html.escape(user_name)}</a>'
            except Exception:
                mention = f'<a href="tg://user?id={user_id}">User</a>'

            editable = await m.reply_text(
                "**🎯 ClassPlus (Without Login)**\n\n"
                "Enter **ORG Code** of your ClassPlus app (e.g. `qsvfn` or `https://qsvfn.courses.store`):"
            )

            try:
                input1 = await bot.listen(chat_id=m.chat.id, filters=filters.user(user_id), timeout=120)
                raw_org = (input1.text or "").strip()
                await _safe_delete(input1)
            except (ListenerTimeout, asyncio.TimeoutError):
                await editable.edit("⏱️ **Timeout!** You took too long to respond.")
                return
            except Exception as e:
                LOGGER.exception("freecp error listening for org code: %s", e)
                await editable.edit(ux.fail("Something went wrong while reading your ORG code. Please try again."))
                return

            org_code = _normalize_org_code(raw_org)
            if not org_code:
                await editable.edit("❌ **Invalid ORG Code.** Please send a valid ClassPlus org code (e.g. `qsvfn`).")
                return

            await editable.edit(f"🔍 Looking up ClassPlus org `{org_code}`...")
            org_hash, fallback_app_name = await _resolve_org_hash(session, org_code, headers)
            if not org_hash:
                await editable.edit(
                    f"❌ **No ClassPlus app found for ORG Code `{org_code}`.**\n\n"
                    "Double-check the org code or try pasting `https://<orgcode>.courses.store`."
                )
                return

            courses: List[Dict[str, Any]] = []
            last_err = ""
            for lim in (100, 20):
                async with session.get(
                    f"https://api.classplusapp.com/v2/course/preview/similar/{org_hash}",
                    params={"limit": lim},
                    headers=headers,
                ) as response:
                    if response.status == 200:
                        res_json = await response.json(content_type=None)
                        data = res_json.get("data", {}) if isinstance(res_json, dict) else {}
                        courses = data.get("coursesData") or []
                        if courses:
                            break
                    else:
                        last_err = f"HTTP {response.status}: {(await response.text(errors='replace'))[:200]}"

            if not courses:
                if last_err:
                    LOGGER.warning("freecp no courses for org %s: %s", org_code, last_err)
                await editable.edit(
                    ux.fail(f"Didn't find any free courses for ORG `{org_code}`. Double-check the org code and try again.")
                )
                return

            lines = []
            all_indices = []
            for cnt, course in enumerate(courses):
                name = str(course.get("name") or "Untitled").strip()
                tag = "🔒 Paid, needs login" if _is_paid_course(course) else "Free"
                idx = cnt + 1
                lines.append(f"{idx}. {name} — {tag}")
                all_indices.append(str(idx))

            text_body = "\n".join(lines)
            copy_paste_format = "&".join(all_indices[:25])
            list_msg = None

            if len(text_body) > 3200:
                list_file = f"{user_id}_{org_code}_cp_courses.txt"
                with open(list_file, "w", encoding="utf-8") as lf:
                    lf.write(text_body)
                await _safe_delete(editable)
                editable = None
                try:
                    list_msg = await m.reply_document(
                        document=list_file,
                        file_name=f"{org_code}_courses.txt",
                        caption=(
                            f"🎯 **ClassPlus Public Courses (`{org_code}`)** — `{len(courses)}` found\n\n"
                            "Send index number(s) separated by `&` (e.g. `1&2&3`), `all`, or a **batch name** to search."
                        ),
                    )
                finally:
                    try:
                        os.remove(list_file)
                    except OSError:
                        pass
            else:
                prompt_text = (
                    f"**Send index number of the Batch (`{org_code}`)**\n\n"
                    f"```\n{text_body}\n```\n\n"
                    f"**Multiple batches:** `1&2&3` (or copy: `{copy_paste_format}`)\n"
                    "**Or send part of the Batch Name to match.**"
                )
                try:
                    await editable.edit(prompt_text)
                except Exception:
                    editable = await m.reply_text(prompt_text)

            try:
                input2 = await bot.listen(chat_id=m.chat.id, filters=filters.user(user_id), timeout=120)
                raw_text2 = (input2.text or "").strip()
                await _safe_delete(input2)
            except (ListenerTimeout, asyncio.TimeoutError):
                target = list_msg or editable
                if target:
                    try:
                        await target.edit("⏱️ **Timeout!** You took too long to respond.")
                    except Exception:
                        await m.reply_text("⏱️ **Timeout!** You took too long to respond.")
                return
            except Exception as e:
                LOGGER.exception("freecp error listening for batch selection: %s", e)
                await m.reply_text(ux.fail("Something went wrong while reading your selection. Please try again."))
                return

            selected_batches = _select_courses(courses, raw_text2)
            if not selected_batches:
                await m.reply_text(f"❌ **No matching batch found for:** `{raw_text2}`")
                return

            total_batches = len(selected_batches)
            processed_batches = 0

            for batch_index, course in selected_batches:
                start_time = time.time()
                thumb_path = None
                if getattr(config, "THUMB_URL", ""):
                    thumb_path = await download_thumbnail(session, config.THUMB_URL)

                selected_batch_id = course.get("id")
                selected_batch_name = str(course.get("name") or f"Batch_{batch_index}")
                clean_batch_name = _safe_filename(selected_batch_name, fallback=f"batch_{batch_index}")

                if _is_paid_course(course):
                    processed_batches += 1
                    await m.reply_text(
                        ux.card(
                            "🔒 PAID COURSE",
                            f"<b>{html.escape(selected_batch_name)}</b> is a paid course, so it needs a login. "
                            "Without login only free courses can be extracted.\n\n"
                            "For paid batches use the login extractor: "
                            "📥 Extractor → Login Extractors → ClassPlus (/classplus).\n\n"
                            f"Extracted by: {ux.credit_link()}",
                        )
                    )
                    continue

                status_msg = await m.reply_text(
                    f"**📥 Extracting {processed_batches + 1}/{total_batches}\nBatch:** `{selected_batch_name}`"
                )

                batch_headers = {
                    "Accept": "application/json, text/plain, */*",
                    "region": "IN",
                    "accept-language": "EN",
                    "Api-Version": "22",
                    "tutorWebsiteDomain": f"https://{org_code}.courses.store",
                }

                try:
                    async with session.get(
                        "https://api.classplusapp.com/v2/course/preview/org/info",
                        params={"courseId": str(selected_batch_id)},
                        headers=batch_headers,
                    ) as resp:
                        if resp.status != 200:
                            err_body = (await resp.text(errors="replace"))[:200]
                            LOGGER.warning(
                                "freecp batch %s fetch failed: HTTP %s %s",
                                selected_batch_name, resp.status, err_body,
                            )
                            await m.reply_text(
                                ux.fail(f"Couldn't fetch batch `{selected_batch_name}` right now. Please try again later.")
                            )
                            continue

                        res_json = await resp.json(content_type=None)
                        info_data = res_json.get("data") if isinstance(res_json, dict) else None
                        batch_token = info_data.get("hash") if isinstance(info_data, dict) else None
                        app_name = (
                            (info_data.get("name") if isinstance(info_data, dict) else None)
                            or fallback_app_name
                            or org_code
                        )
                        if not batch_token:
                            await m.reply_text(
                                ux.fail(f"Couldn't open a preview for `{selected_batch_name}`. It may need a login.")
                            )
                            continue

                        course_content, video_count, pdf_count, image_count, locked_count = (
                            await get_cpwp_course_content(session, headers, str(batch_token))
                        )

                        if course_content:
                            batch_filename = f"{user_id}_{clean_batch_name}_{batch_index}.txt"
                            with open(batch_filename, "w", encoding="utf-8") as f:
                                f.write("".join(course_content))

                            elapsed = time.time() - start_time
                            mins, secs = int(elapsed // 60), int(elapsed % 60)
                            if mins == 0:
                                formatted_time = f"{elapsed:.2f} seconds" if secs < 1 else f"{secs} seconds"
                            else:
                                formatted_time = f"{mins} minutes {secs} seconds"

                            caption = (
                                f"࿇ ══━━{mention}━━══ ࿇\n\n"
                                f"🌀 <b>Aᴘᴘ Nᴀᴍᴇ</b> : {html.escape(str(app_name))}\n"
                                f"🔑 <b>Oʀɢ Cᴏᴅᴇ</b> : <code>{html.escape(org_code)}</code>\n"
                                f"============================\n\n"
                                f"🎯 <b>Bᴀᴛᴄʜ Nᴀᴍᴇ</b> : <code>{html.escape(selected_batch_name)}</code>\n"
                                f"<blockquote>🎬 : {video_count} | 📁 : {pdf_count} | 🖼 : {image_count} | 🔒 : {locked_count}</blockquote>\n\n"
                                f"🌐 <b>Jᴏɪɴ Us</b> : {join}\n"
                                f"⌛ <b>Tɪᴍᴇ Tᴀᴋᴇɴ</b> : {formatted_time}\n"
                                f"❄️ <b>Dᴀᴛᴇ</b> : {_now_ist_str()} IST\n"
                                f"🏷 <b>Exᴛʀᴀᴄᴛᴇᴅ Bʏ</b> : {ux.credit_link()}"
                            )

                            try:
                                send_kwargs: Dict[str, Any] = {
                                    "document": batch_filename,
                                    "file_name": ux.fname("CLAT OWNER", selected_batch_name),
                                    "caption": caption,
                                }
                                if thumb_path and os.path.exists(thumb_path):
                                    send_kwargs["thumb"] = thumb_path
                                await m.reply_document(**send_kwargs)

                                for log_cid in (CHANNEL_ID, PREMIUM_LOGS):
                                    if log_cid:
                                        try:
                                            await app.send_document(chat_id=log_cid, **send_kwargs)
                                        except Exception as ce:
                                            LOGGER.warning("Skipping log channel %s: %s", log_cid, ce)
                            except Exception as e:
                                LOGGER.exception("Error sending document for %s: %s", selected_batch_name, e)
                                await m.reply_text(ux.fail(f"Couldn't send the file for `{selected_batch_name}`. Please try again."))
                            finally:
                                for tmp in (batch_filename, thumb_path):
                                    if tmp and os.path.exists(tmp):
                                        try:
                                            os.remove(tmp)
                                        except OSError:
                                            pass
                        elif locked_count > 0:
                            await m.reply_text(
                                ux.card(
                                    "🔒 LOGIN REQUIRED",
                                    f"No free links found in <b>{html.escape(selected_batch_name)}</b> "
                                    f"({locked_count} locked/paid items).\n\n"
                                    "Without login the server only shares free/demo content. "
                                    "For paid items use the login extractor: "
                                    "📥 Extractor → Login Extractors → ClassPlus (/classplus).\n\n"
                                    f"Extracted by: {ux.credit_link()}",
                                )
                            )
                        else:
                            await m.reply_text(ux.info(f"No content found in batch `{selected_batch_name}`."))
                except Exception as e:
                    LOGGER.exception("freecp error processing batch %s: %s", selected_batch_name, e)
                    await m.reply_text(ux.fail(f"Couldn't process batch `{selected_batch_name}`. Please try again later."))
                finally:
                    processed_batches += 1
                    await _safe_delete(status_msg)
                    if thumb_path and os.path.exists(thumb_path):
                        try:
                            os.remove(thumb_path)
                        except OSError:
                            pass

            await m.reply_text(f"✅ **Completed processing {processed_batches}/{total_batches} batch(es).**")
            await _safe_delete(editable)
            await _safe_delete(list_msg)

        except Exception as e:
            LOGGER.exception("Error in process_cpwp: %s", e)
            error_msg = ux.fail("Something went wrong with ClassPlus (Without Login). Please try again later.")
            if editable:
                try:
                    await editable.edit(error_msg)
                except Exception:
                    await m.reply_text(error_msg)
            else:
                await m.reply_text(error_msg)


@app.on_message(filters.command(["cpwp", "freecp"]) & filters.private)
async def cpwp_command(client: Client, message: Message):
    user_id = message.from_user.id if message.from_user else message.chat.id
    _interactive_set = None
    try:
        from Extractor.modules.uploader_hub import _active_interactive_chats as _interactive_set
        _interactive_set.add(message.chat.id)
    except Exception:
        _interactive_set = None
    try:
        await process_cpwp(client, message, user_id)
    finally:
        if _interactive_set is not None:
            _interactive_set.discard(message.chat.id)
