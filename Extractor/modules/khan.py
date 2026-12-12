import logging
import os
import requests
import time
import json
import asyncio
import aiohttp
import aiofiles
from datetime import datetime, timedelta
import pytz
from concurrent.futures import ThreadPoolExecutor, as_completed
from pyrogram import Client
from pyrogram.types import Message
from pyrogram.enums import ParseMode
from config import CHANNEL_ID, THUMB_URL,BOT_TEXT
import zipfile
from io import BytesIO
from Extractor.core import ux

try:
    from Extractor.modules.txt_archive import archive_txt as _archive_txt
except Exception:
    async def _archive_txt(*_a, **_k):
        return None

# Constants
MAX_WORKERS = 5000
MAX_RETRIES = 15
TIMEOUT = 90
UPDATE_INTERVAL = 15
SESSION_TIMEOUT = 200

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def khan_login(app: Client, message: Message):
    """Start the KGS extraction process."""
    try:
        start_time = time.time()
        
        # Initial message
        editable = await message.reply_text(
            ux.card("🎯 KHAN GS", "ID & Password is format me bhejo: <code>ID*Password</code>")
        )
        
        input1 = await app.listen(chat_id=message.chat.id)
        raw_text = input1.text
        await input1.delete()
        
        if '*' not in raw_text:
            await editable.edit_text(
                ux.card("🎯 KHAN GS", ux.fail("Galat format, ID aur password is format me bhejo: <code>ID*Password</code>"))
            )
            return
            
        user_id, password = raw_text.split('*', 1)
        
        # Setup headers
        headers = {
            "Host": "khanglobalstudies.com",
            "content-type": "application/x-www-form-urlencoded",
            "accept-encoding": "gzip",
            "user-agent": "okhttp/3.9.1",
        }
        
        # Login
        try:
            login_url = "https://khanglobalstudies.com/api/login-with-password"
            data = {
                "phone": user_id,
                "password": password,
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(login_url, headers=headers, data=data, timeout=TIMEOUT) as response:
                    if response.status != 200:
                        await editable.edit_text(ux.card("🎯 KHAN GS", ux.fail("Login fail, credentials check karke dobara try karo")))
                        return
                    
                    response_data = await response.json()
                    if "token" not in response_data:
                        await editable.edit_text(ux.card("🎯 KHAN GS", ux.fail("Login fail, token nahi mila")))
                        return
                        
                    token = response_data["token"]
                    
            # Update headers with token
            headers["authorization"] = f"Bearer {token}"
            
            # Fetch courses
            courses_url = "https://khanglobalstudies.com/api/user/v2/courses"
            async with aiohttp.ClientSession() as session:
                async with session.get(courses_url, headers=headers, timeout=TIMEOUT) as response:
                    if response.status != 200:
                        await editable.edit_text(ux.card("🎯 KHAN GS", ux.fail("Courses fetch nahi hue")))
                        return
                        
                    courses = await response.json()
                    
            if not courses:
                await editable.edit_text(ux.card("🎯 KHAN GS", ux.fail("Account me koi course nahi mila")))
                return
                
            # Format batch information
            batch_text = ""
            batch_ids = []
            
            for course in courses:
                batch_text += f"<code>{course['id']}</code> - <b>{course['title']}</b> 💰\n\n"
                batch_ids.append(str(course['id']))
                
            await editable.edit_text(
                ux.card("🎯 KHAN GS BATCHES", ux.ok("Login successful") + f"\n\n{batch_text}")
            )
            
            # Ask for batch selection
            input2 = await app.ask(
                message.chat.id,
                ux.card(
                    "🎯 KHAN GS",
                    "👉 Download ke liye Batch ID bhejo\n\n"
                    f"Sabhi batches ke liye: <code>{'&'.join(batch_ids)}</code>\n"
                    "Multiple IDs '&' se alag karke bhejo"
                )
            )
            
            selected_ids = input2.text.strip().split('&')
            await input2.delete()
            await editable.delete()
            
            # Process each selected batch
            for batch_id in selected_ids:
                batch_id = batch_id.strip()
                progress_msg = await message.reply_text(
                    ux.card("🎯 KHAN GS", ux.working(f"Batch start: <code>{batch_id}</code>"))
                )
                
                # Get batch details
                selected_batch = next((b for b in courses if str(b['id']) == batch_id), None)
                if not selected_batch:
                    await progress_msg.edit_text(ux.card("🎯 KHAN GS", ux.fail(f"Galat batch ID: {batch_id}")))
                    continue
                    
                # Extract content
                await extract_content(app, message, headers, selected_batch, progress_msg)
                
        except Exception as e:
            logger.error(f"Error in login process: {e}")
            await editable.edit_text(ux.card("🎯 KHAN GS", ux.fail(f"Login error: <code>{str(e)}</code>")))
            
    except Exception as e:
        logger.error(f"Error in khan_login: {e}")
        await message.reply_text(ux.card("🎯 KHAN GS", ux.fail(f"Error: <code>{str(e)}</code>")))

async def extract_content(app, message, headers, batch, progress_msg):
    """Extract content with improved error handling and workers."""
    try:
        start_time = time.time()
        batch_id = batch['id']
        batch_name = batch['title']
        
        # Fetch lessons
        lessons_url = f"https://khanglobalstudies.com/api/user/courses/{batch_id}/v2-lessons"
        async with aiohttp.ClientSession() as session:
            async with session.get(lessons_url, headers=headers, timeout=TIMEOUT) as response:
                if response.status != 200:
                    await progress_msg.edit_text(ux.card("🎯 KHAN GS", ux.fail("Lessons fetch nahi hue")))
                    return
                lessons = await response.json()
                
        total_lessons = len(lessons)
        if not total_lessons:
            await progress_msg.edit_text(ux.card("🎯 KHAN GS", ux.fail("Is batch me koi lesson nahi mila")))
            return
            
        # Initialize content storage
        all_urls = []
        topic_wise_content = {}
        
        # Process lessons with ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = []
            for lesson in lessons:
                future = executor.submit(
                    process_lesson,
                    lesson,
                    headers,
                    TIMEOUT
                )
                futures.append(future)
                
            # Process results
            completed = 0
            for future in as_completed(futures):
                try:
                    lesson_content = future.result()
                    if lesson_content:
                        lesson_name, urls, topic_content = lesson_content
                        all_urls.extend(urls)
                        if topic_content:  # Only add if there's content
                            topic_wise_content[lesson_name] = topic_content
                        
                    completed += 1
                    if completed % 3 == 0:
                        await progress_msg.edit_text(
                            ux.card(
                                "🎯 KHAN GS",
                                ux.working(f"{completed}/{total_lessons} lessons") + f"\n🔗 Links: {len(all_urls)}"
                            )
                        )
                except Exception as e:
                    logger.error(f"Error processing lesson: {e}")
                    continue
                    
        if not all_urls:
            await progress_msg.edit_text(ux.card("🎯 KHAN GS", ux.fail("Is batch me koi content nahi mila")))
            return
            
        # Create simple txt file with URLs
        txt_filename = f"KGS_{batch_name}_{int(time.time())}.txt"
        async with aiofiles.open(txt_filename, 'w', encoding='utf-8') as f:
            await f.write('\n'.join(all_urls))
            
        # Create zip file with topic-wise content
        zip_filename = f"KGS_{batch_name}_{int(time.time())}_topics.zip"
        try:
            with zipfile.ZipFile(zip_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for topic, content in topic_wise_content.items():
                    # Sanitize topic name for filename
                    safe_topic = "".join(x for x in topic if x.isalnum() or x in (' ', '-', '_')).strip()
                    topic_filename = f"{safe_topic}.txt"
                    zipf.writestr(topic_filename, '\n'.join(content))
        except Exception as e:
            logger.error(f"Error creating ZIP file: {e}")
            # Continue without ZIP if there's an error
            
        # Count content types based on URLs
        video_count = sum(1 for url in all_urls if any(ext in url.lower() for ext in ['.mp4', '.m3u8', '.mpd', 'youtu.be', 'youtube.com', '/videos/', '/video/']))
        pdf_count = sum(1 for url in all_urls if '.pdf' in url.lower())
        other_count = len(all_urls) - (video_count + pdf_count)
        
        # Prepare caption
        duration = time.time() - start_time
        minutes, seconds = divmod(duration, 60)
        
        caption = ux.card(
            "🎯 KHAN GS EXTRACTED",
            f"📱 App: Khan GS\n"
            f"📚 Batch: {batch_name} (ID: {batch_id})\n"
            f"⏱ Time: {int(minutes):02d}:{int(seconds):02d}\n"
            f"📅 Date: {datetime.now(pytz.timezone('Asia/Kolkata')).strftime('%d-%m-%Y %H:%M:%S')} IST\n\n"
            f"📁 Total: {len(all_urls)}\n"
            f"🎬 Videos: {video_count}\n"
            f"📄 PDFs: {pdf_count}\n"
            f"📦 Others: {other_count}\n"
            f"📚 Topics: {len(topic_wise_content)}\n\n"
            f"🚀 Extracted by: @{(await app.get_me()).username}\n"
            f"{BOT_TEXT}"
        )
        
        # Send files
        try:
            # Send simple txt file
            await app.send_document(
                message.chat.id,
                document=txt_filename,
                caption=f"{caption}\n\n👉 Simple URL list file",
                parse_mode=ParseMode.HTML
            )
            await app.send_document(CHANNEL_ID, document=txt_filename, caption=caption)
            await _archive_txt(app, txt_filename, "Khan")

            # Send zip file if it was created successfully
            if os.path.exists(zip_filename):
                await app.send_document(
                    message.chat.id,
                    document=zip_filename,
                    caption=f"{caption}\n\n👉 Topic-wise content ZIP",
                    parse_mode=ParseMode.HTML
                )
                await app.send_document(CHANNEL_ID, document=zip_filename, caption=caption)
            
            # Final status
            await progress_msg.edit_text(
                ux.card(
                    "🎯 KHAN GS",
                    ux.ok("Extraction complete") +
                    f"\n📂 Lessons: {total_lessons}\n🔗 Links: {len(all_urls)}\n📤 Files bhej diye"
                )
            )
            
        except Exception as e:
            logger.error(f"Error sending files: {e}")
            await progress_msg.edit_text(ux.card("🎯 KHAN GS", ux.fail(f"File bhejne me error: {str(e)}")))
            
        finally:
            # Cleanup
            try:
                os.remove(txt_filename)
                if os.path.exists(zip_filename):
                    os.remove(zip_filename)
            except:
                pass
                
    except Exception as e:
        logger.error(f"Error in extract_content: {e}")
        await progress_msg.edit_text(
            ux.card("🎯 KHAN GS", ux.fail(f"Extraction error: <code>{str(e)}</code>") + "\nDobara try karo")
        )

def process_lesson(lesson, headers, timeout):
    """Process a single lesson (runs in thread)."""
    try:
        lesson_name = lesson.get('name', 'Untitled Lesson')
        lesson_id = lesson.get('id')
        if not lesson_id:
            return None
            
        # Get lesson details
        lesson_url = f"https://khanglobalstudies.com/api/lessons/{lesson_id}"
        response = requests.get(lesson_url, headers=headers, timeout=timeout)
        if response.status_code != 200:
            return None
            
        lesson_data = response.json()
        urls = []
        topic_content = []
        
        # Process videos
        videos = lesson_data.get('videos', [])
        for video in videos:
            name = video.get('name', 'Untitled Video')
            url = video.get('video_url', '')
            if url:
                urls.append(f"{name}: {url}")
                topic_content.append(f"🎬 {name}\n{url}")
                
        # Process PDFs/Notes
        notes = lesson_data.get('notes', [])
        for note in notes:
            name = note.get('name', 'Untitled Note')
            url = note.get('url', '')
            if url:
                urls.append(f"{name}: {url}")
                topic_content.append(f"📄 {name}\n{url}")
                
        return lesson_name, urls, topic_content
        
    except Exception as e:
        logger.error(f"Error processing lesson: {e}")
        return None
