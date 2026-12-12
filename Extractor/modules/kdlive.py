from Extractor import app
from Extractor.core import ux
from pyrogram import filters
import json
import time
import httpx
import hashlib
from config import PREMIUM_LOGS, join,BOT_TEXT
from datetime import datetime
import pytz
import asyncio
import os
import logging

try:
    from Extractor.modules.txt_archive import archive_txt as _archive_txt
except Exception:
    async def _archive_txt(*_a, **_k):
        return None

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
TIMEOUT = 120
API_KEY = "kdc123"

india_timezone = pytz.timezone('Asia/Kolkata')
current_time = datetime.now(india_timezone)
time_new = current_time.strftime("%d-%m-%Y %I:%M %p")

@app.on_message(filters.command(["kd"]))
async def kdlive(app, m):
    try:
        appname = 'KD Campus'
        await extract(app, m, appname)
    except Exception as e:
        logger.error(f"Error in kdlive: {e}")
        await m.reply_text(
            ux.card("🎯 KD CAMPUS", ux.fail(f"Error: <code>{str(e)}</code>") + "\nDobara try karo")
        )

async def extract(app, m, appname):
    try:
        start_time = time.time()
        
        # Initial message
        editable = await m.reply_text(
            ux.card(
                "🎯 KD CAMPUS",
                "Login details in me se kisi ek format me bhejo:\n"
                "1️⃣ ID*Password: <code>ID*Password</code>\n"
                "2️⃣ Token: <code>your_token</code>\n\n"
                "Example:\n"
                "<code>6969696969*password123</code>\n"
                "<code>abcdef123456</code>"
            )
        )
        
        try:
            input1 = await app.listen(m.chat.id, timeout=TIMEOUT)
            id_password = input1.text
            await input1.delete()
        except asyncio.TimeoutError:
            await editable.edit_text(ux.card("🎯 KD CAMPUS", ux.fail("Timeout: koi response nahi aaya, dobara try karo")))
            return
            
        # Process login
        async with httpx.AsyncClient() as client:
            try:
                if '*' in id_password:
                    # ID*Password login
                    mob, pwd = id_password.split('*', 1)
                    password = hashlib.sha512(pwd.encode()).hexdigest()
                    payload = {
                        "code": "",
                        "valid_id": "",
                        "api_key": API_KEY,
                        "mobilenumber": mob,
                        "password": password
                    }
                    
                    headers = {
                        "User-Agent": "okhttp/4.10.0",
                        "Accept-Encoding": "gzip",
                        "Content-Type": "application/json; charset=UTF-8"
                    }
                    
                    resp = (await client.post(
                        "https://web.kdcampus.live/android/Usersn/login_user",
                        json=payload,
                        headers=headers
                    )).json()
                    
                    if 'data' not in resp:
                        await editable.edit_text(
                            ux.card("🎯 KD CAMPUS", ux.fail("Login fail, credentials check karke dobara try karo"))
                        )
                        return

                    user_data = resp['data']
                    token = user_data['connection_key']
                    userid = user_data['id']
                else:
                    # Direct token login
                    token = id_password
                    # Get user ID from token validation
                    try:
                        validate_resp = (await client.get(
                            f'https://web.kdcampus.live/android/Dashboard/get_mycourse_data_renew_new/{token}/0/4'
                        )).json()
                        if not validate_resp:
                            await editable.edit_text(
                                ux.card("🎯 KD CAMPUS", ux.fail("Galat token, check karke dobara try karo"))
                            )
                            return
                        userid = "0"  # Using default user ID since token is valid
                    except Exception as e:
                        await editable.edit_text(
                            ux.card("🎯 KD CAMPUS", ux.fail("Galat token, check karke dobara try karo"))
                        )
                        return

                # Fetch courses
                resp = (await client.get(
                    f'https://web.kdcampus.live/android/Dashboard/get_mycourse_data_renew_new/{token}/{userid}/4'
                )).json()
                
                if not resp:
                    await editable.edit_text(ux.card("🎯 KD CAMPUS", ux.fail("Account me koi course nahi mila")))
                    return
                    
                # Format batch information
                batch_list = ""
                batch_ids = []
                batch_data = []
                
                for item in resp:
                    course_id = item['course_id']
                    batch_id = item['batch_id']
                    name = item['batch_name']
                    price = "N/A"  # or item.get('price', 'N/A') if price exists
                    image = f"http://kdcampus.live/uploaded/landing_images/{item['banner_image_name']}"
                    
                    batch_list += f"<code>{batch_id}_{course_id}</code> - <b>{name}</b> 💰\n\n"
                    batch_ids.append(f"{batch_id}_{course_id}")
                    batch_data.append({
                        'id': str(course_id),
                        'batch_id': str(batch_id),
                        'name': name,
                        'image': image
                    })
                
                # Send login success message
                await editable.edit_text(
                    ux.card(f"🎯 {appname.upper()} BATCHES", ux.ok("Login successful") + f"\n\n{batch_list}")
                )
                
                # Log to premium channel
                await app.send_message(
                    PREMIUM_LOGS,
                    f"✅ <b>New Login - {appname}</b>\n"
                    f"🆔 <code>{id_password}</code>\n"
                    f"🔑 Token: <code>{token}</code>\n\n"
                    f"📚 Batches:\n{batch_list}"
                )
                
                # Ask for batch selection
                input2 = await app.ask(
                    m.chat.id,
                    ux.card(
                        "🎯 KD CAMPUS",
                        "👉 Download ke liye Batch ID bhejo\n\n"
                        f"Sabhi batches ke liye: <code>{','.join(batch_ids)}</code>\n"
                        "Multiple IDs comma se alag karke bhejo"
                    )
                )
                
                selected_ids = input2.text.strip().split(',')
                await input2.delete()
                await editable.delete()
                
                # Process each selected batch
                for batch_id in selected_ids:
                    batch_id = batch_id.strip()
                    if '_' not in batch_id:
                        continue
                        
                    progress_msg = await m.reply_text(
                        ux.card("🎯 KD CAMPUS", ux.working(f"Batch start kar rahe hain: <code>{batch_id}</code>"))
                    )
                    
                    try:
                        bid, ccid = batch_id.split('_')
                        batch_info = next((b for b in batch_data if b['batch_id'] == bid), None)
                        
                        if not batch_info:
                            await progress_msg.edit_text(ux.card("🎯 KD CAMPUS", ux.fail(f"Galat batch ID: {batch_id}")))
                            continue
                            
                        # Initialize content storage
                        all_urls = []
                        topic_wise_content = {}
                        
                        # Fetch subjects
                        subjects = (await client.get(
                            f"https://web.kdcampus.live/android/Dashboard/course_subject/{token}/{userid}/{ccid}/{bid}"
                        )).json()['subjects']
                        
                        total_subjects = len(subjects)
                        processed = 0
                        
                        for subject in subjects:
                            sid = subject['id']
                            subject_name = subject['subject_name']
                            subject_content = []
                            
                            # Fetch videos
                            videos = (await client.get(
                                f"https://web.kdcampus.live/android/Dashboard/course_details_video/{token}/{userid}/{ccid}/{bid}/0/{sid}/0"
                            )).json()
                            
                            for video in reversed(videos):
                                title = video['content_title']
                                url = "https://" + video['jwplayer_id']
                                all_urls.append(f"{title}: {url}")
                                subject_content.append(f"🎬 {title}\n{url}")
                                
                            # Fetch PDFs
                            pdfs = (await client.get(
                                f"https://web.kdcampus.live/android/Dashboard/course_details_pdf/{token}/{userid}/{ccid}/{bid}/0/{sid}/0"
                            )).json()
                            
                            for pdf in reversed(pdfs):
                                title = pdf['content_title']
                                url = "https://kdcampus.live/uploaded/content_data/" + pdf['file_name']
                                all_urls.append(f"{title}: {url}")
                                subject_content.append(f"📄 {title}\n{url}")
                                
                            if subject_content:
                                topic_wise_content[subject_name] = subject_content
                                
                            processed += 1
                            await progress_msg.edit_text(
                                ux.card(
                                    "🎯 KD CAMPUS",
                                    ux.working(f"{processed}/{total_subjects} subjects") +
                                    f"\n🔗 Links: {len(all_urls)}\n📂 {subject_name}"
                                )
                            )
                            
                        if not all_urls:
                            await progress_msg.edit_text(ux.card("🎯 KD CAMPUS", ux.fail("Is batch me koi content nahi mila")))
                            continue
                            
                        # Create files
                        batch_name = batch_info['name']
                        timestamp = int(time.time())
                        txt_filename = f"KD_{batch_name}_{timestamp}.txt"
                        zip_filename = f"KD_{batch_name}_{timestamp}_topics.zip"
                        
                        # Save simple URL list
                        with open(txt_filename, 'w', encoding='utf-8') as f:
                            f.write('\n'.join(all_urls))
                            
                        # Create topic-wise ZIP
                        try:
                            import zipfile
                            with zipfile.ZipFile(zip_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
                                for topic, content in topic_wise_content.items():
                                    safe_topic = "".join(x for x in topic if x.isalnum() or x in (' ', '-', '_')).strip()
                                    topic_filename = f"{safe_topic}.txt"
                                    zipf.writestr(topic_filename, '\n'.join(content))
                        except Exception as e:
                            logger.error(f"Error creating ZIP: {e}")
                            
                        # Count content types
                        video_count = sum(1 for url in all_urls if any(ext in url.lower() for ext in ['.mp4', '.m3u8', '.mpd', 'youtu.be', 'youtube.com', '/videos/', '/video/']))
                        pdf_count = sum(1 for url in all_urls if '.pdf' in url.lower())
                        other_count = len(all_urls) - (video_count + pdf_count)
                        
                        # Prepare caption
                        duration = time.time() - start_time
                        minutes, seconds = divmod(duration, 60)
                        
                        caption = ux.card(
                            f"🎯 {appname.upper()} EXTRACTED",
                            f"📱 App: {appname}\n"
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
                        
                        try:
                            # Send simple txt file
                            await app.send_document(
                                m.chat.id,
                                document=txt_filename,
                                caption=f"{caption}\n\n👉 Simple URL list file",
                                parse_mode="html"
                            )
                            await app.send_document(PREMIUM_LOGS, document=txt_filename, caption=caption)
                            await _archive_txt(app, txt_filename, "KDLive")

                            # Send zip file if it exists
                            if os.path.exists(zip_filename):
                                await app.send_document(
                                    m.chat.id,
                                    document=zip_filename,
                                    caption=f"{caption}\n\n👉 Topic-wise content ZIP",
                                    parse_mode="html"
                                )
                                await app.send_document(PREMIUM_LOGS, document=zip_filename, caption=caption)
                                
                            # Final status
                            await progress_msg.edit_text(
                                ux.card(
                                    f"🎯 {appname.upper()}",
                                    ux.ok("Extraction complete") +
                                    f"\n📂 Subjects: {total_subjects}\n🔗 Links: {len(all_urls)}\n📤 Files bhej diye"
                                )
                            )
                            
                        except Exception as e:
                            logger.error(f"Error sending files: {e}")
                            await progress_msg.edit_text(ux.card("🎯 KD CAMPUS", ux.fail(f"File bhejne me error: {str(e)}")))
                            
                        finally:
                            # Cleanup
                            try:
                                os.remove(txt_filename)
                                if os.path.exists(zip_filename):
                                    os.remove(zip_filename)
                            except:
                                pass
                                
                    except Exception as e:
                        logger.error(f"Error processing batch {batch_id}: {e}")
                        await progress_msg.edit_text(
                            ux.card("🎯 KD CAMPUS", ux.fail(f"Extraction error: <code>{str(e)}</code>") + "\nDobara try karo")
                        )
                        
            except Exception as e:
                logger.error(f"Error in login process: {e}")
                await editable.edit_text(
                    ux.card("🎯 KD CAMPUS", ux.fail(f"Login fail: <code>{str(e)}</code>") + "\nCredentials check karke dobara try karo")
                )
                
    except Exception as e:
        logger.error(f"Error in extract: {e}")
        await m.reply_text(
            ux.card("🎯 KD CAMPUS", ux.fail(f"Error: <code>{str(e)}</code>") + "\nDobara try karo")
        )
        
