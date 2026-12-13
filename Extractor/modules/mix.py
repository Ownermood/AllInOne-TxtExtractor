import asyncio
import aiohttp
import json
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from base64 import b64decode
from pyrogram import filters
import cloudscraper
from Extractor import app
from Extractor.core import ux
from Extractor.core import appx_folder
from config import PREMIUM_LOGS, join,BOT_TEXT
import os
import base64
import time
from datetime import datetime
import pytz
import config 
import logging

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

join = config.join
india_timezone = pytz.timezone('Asia/Kolkata')
current_time = datetime.now(india_timezone)
time_new = current_time.strftime("%d-%m-%Y %I:%M %p")


PREMIUM_LOGS = PREMIUM_LOGS
def decrypt(enc):
    """Decrypt AES encrypted content."""
    try:
        if not enc:
            return ""
        enc = b64decode(enc.split(':')[0])
        key = '638udh3829162018'.encode('utf-8')
        iv = 'fedcba9876543210'.encode('utf-8')
        cipher = AES.new(key, AES.MODE_CBC, iv)
        plaintext = unpad(cipher.decrypt(enc), AES.block_size)
        return plaintext.decode('utf-8')
    except Exception as e:
        logger.error(f"Decryption error: {e}")
        return ""

def decode_base64(encoded_str):
    """Decode base64 encoded string."""
    try:
        decoded_bytes = base64.b64decode(encoded_str)
        return decoded_bytes.decode('utf-8')
    except Exception as e:
        logger.error(f"Base64 decoding error: {e}")
        return ""

async def fetch_item_details(session, api_base, course_id, item, headers):
    """Fetch details for a single item (video/pdf)."""
    try:
        fi = item.get("id")
        vt = item.get("Title", "")
        outputs = []

        async with session.get(
            f"{api_base}/get/fetchVideoDetailsById?course_id={course_id}&folder_wise_course=1&ytflag=0&video_id={fi}",
            headers=headers
        ) as response:
            if not response.headers.get('Content-Type', '').startswith('application/json'):
                logger.error(f"Unexpected response type for video ID {fi}")
                return []

            r4 = await response.json()
            data = r4.get("data")
            if not data:
                return []

            vt = data.get("Title", "")
            vl = data.get("download_link", "")

            # Process video link
            if vl:
                dvl = decrypt(vl)
                if dvl:
                    outputs.append(f"{vt}:{dvl}")
            else:
                # Process encrypted links
                for link in data.get("encrypted_links", []):
                    a = link.get("path")
                    k = link.get("key")
                    if a and k:
                        k1 = decrypt(k)
                        k2 = decode_base64(k1)
                        da = decrypt(a)
                        if da and k2:
                            outputs.append(f"{vt}:{da}*{k2}")
                            break
                    elif a:
                        da = decrypt(a)
                        if da:
                            outputs.append(f"{vt}:{da}")
                            break

            # Process additional materials
            if data.get("material_type") == "VIDEO":
                # Process PDF links
                for pdf_num in range(1, 3):
                    pdf_link = data.get(f"pdf_link{'' if pdf_num == 1 else str(pdf_num)}", "")
                    pdf_key = data.get(f"pdf{'_' if pdf_num == 1 else str(pdf_num)}_encryption_key", "")
                    
                    if pdf_link and pdf_key:
                        dp = decrypt(pdf_link)
                        dpk = decrypt(pdf_key)
                        if dp:
                            if dpk == "abcdefg":
                                outputs.append(f"{vt}:{dp}")
                            else:
                                outputs.append(f"{vt}:{dp}*{dpk}")

        return outputs

    except Exception as e:
        logger.error(f"Error fetching item details: {e}")
        return []

async def fetch_folder_contents(session, api_base, course_id, folder_id, headers):
    """Recursively fetch contents of a folder."""
    try:
        outputs = []
        async with session.get(
            f"{api_base}/get/folder_contentsv2?course_id={course_id}&parent_id={folder_id}",
            headers=headers
        ) as response:
            j = await response.json()
            tasks = []
            
            if "data" in j:
                for item in j["data"]:
                    # Process individual items
                    tasks.append(fetch_item_details(session, api_base, course_id, item, headers))
                    # Recursively process subfolders
                    if item.get("material_type") == "FOLDER":
                        tasks.append(fetch_folder_contents(session, api_base, course_id, item["id"], headers))

            if tasks:
                results = await asyncio.gather(*tasks)
                for res in results:
                    if res:
                        outputs.extend(res)

        return outputs

    except Exception as e:
        logger.error(f"Error fetching folder contents: {e}")
        return []

async def v2_new(app, message, token, userid, hdr1, app_name, raw_text2, api_base, sanitized_course_name, start_time, start, end, pricing, input2, m1, m2, panel=None):
    """Process and extract course content."""
    try:
        own_panel = panel is None
        if own_panel:
            progress_msg = await message.reply_text(
                ux.card("🎯 EXTRACTOR", ux.working(f"Batch start: <code>{sanitized_course_name}</code>"))
            )
        else:
            progress_msg = panel

        # Walk the whole folder tree with capped, paced calls; a busy reply waits
        # only what the server asks (see Extractor/core/appx_folder.py). The old version fired
        # every folder + item call at once and silently dropped rate-limited
        # ones, giving a partial TXT on big folder courses like 12MTC.
        _last = [0.0, 0, 0]

        async def _on_progress(stats):
            now = time.time()
            busy = stats.get("busy_wait", 0)
            rnd = stats.get("retry_round", 0)
            # Edit every 3s; a new busy wait / re-read pass shows within 1s.
            changed = (bool(busy) != bool(_last[2])) or rnd != _last[1]
            if now - _last[0] < (1 if changed else 3):
                return
            _last[0], _last[1], _last[2] = now, rnd, busy
            extra = ""
            if busy:
                extra = f"\n⏳ Server busy — retrying in {busy}s (pace slowed)"
            elif rnd:
                extra = "\n🔁 Re-reading the last skipped parts"
            try:
                await progress_msg.edit_text(ux.card(
                    "🎯 EXTRACTING",
                    f"📦 {sanitized_course_name}\n"
                    + ux.working(f"📂 {stats['folders']} folders · 📄 {stats['items']} items read")
                    + extra
                ))
            except Exception:
                pass

        async with aiohttp.ClientSession() as session:
            all_outputs, _stats = await appx_folder.walk_course(
                session, api_base, raw_text2, hdr1, decrypt, decode_base64,
                on_progress=_on_progress,
            )
            total_items = _stats["items"]

            if _stats["root_failed"] or not all_outputs:
                if own_panel:
                    await progress_msg.edit_text(ux.card("🎯 EXTRACTOR", ux.fail(
                        "Couldn't read this batch right now — the app server is busy. Please try again shortly."
                        if _stats["root_failed"] else "No content found in this batch")))
                return False

            _missed = _stats["folders_failed"] + _stats["items_failed"]
            _missed_line = (
                f"⚠️ Couldn't read: {_stats['folders_failed']} folders · {_stats['items_failed']} items (server busy)\n"
                if _missed else ""
            )

            # Count content types
            video_count = sum(1 for url in all_outputs if any(ext in url.lower() for ext in ['.mp4', '.m3u8', '.mpd']))
            pdf_count = sum(1 for url in all_outputs if '.pdf' in url.lower())
            encrypted_count = sum(1 for url in all_outputs if '*' in url)

            # Save content to file (human-readable name, no account id)
            file_name = ux.fname(app_name, sanitized_course_name)
            with open(file_name, 'w', encoding='utf-8') as f:
                f.write('\n'.join(all_outputs))

            # Calculate duration
            end_time = datetime.now()
            duration = end_time - datetime.fromtimestamp(start_time)
            minutes, seconds = divmod(duration.total_seconds(), 60)

            # Prepare caption
            caption = ux.card(
                "🎯 COURSE EXTRACTED",
                f"📱 App: {app_name}\n"
                f"📚 Batch: {sanitized_course_name}\n"
                f"⏱ Time: {int(minutes):02d}:{int(seconds):02d}\n"
                f"📅 Date: {datetime.now(pytz.timezone('Asia/Kolkata')).strftime('%d-%m-%Y %H:%M:%S')} IST\n\n"
                f"📁 Total: {len(all_outputs)}\n"
                f"🎬 Videos: {video_count}\n"
                f"📄 PDFs: {pdf_count}\n"
                f"🔐 Protected: {encrypted_count}\n"
                + _missed_line + "\n"
                f"🚀 Extracted by: {ux.credit_link()}"
            )

            # Send file
            await message.reply_document(
                document=file_name,
                caption=caption,
            )
            await app.send_document(PREMIUM_LOGS, file_name, caption=caption)

            # Cleanup
            try:
                os.remove(file_name)
            except:
                pass

            # Delete temporary messages
            for msg in [input2, m1, m2]:
                if not msg:
                    continue
                try:
                    await msg.delete()
                except:
                    pass

            if own_panel:
                await progress_msg.edit_text(
                    ux.card(
                        "🎯 EXTRACTOR",
                        ux.ok("Extraction complete") + f"\n📚 Processed: {total_items} items\n📤 File sent"
                    )
                )
            return True

    except Exception as e:
        logger.error(f"Error in v2_new: {e}")
        if own_panel:
            await message.reply_text(
                ux.card("🎯 EXTRACTOR", ux.fail("Couldn't read this batch right now — please try again shortly."))
            )
        return False
                              
