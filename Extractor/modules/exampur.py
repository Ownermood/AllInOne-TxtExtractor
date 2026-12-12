import json
import os
import requests
from pyrogram import filters
from pyrogram import Client, filters
from pyrogram.types import *
import cloudscraper
from Extractor import app
from Extractor.core import ux
from datetime import datetime
import pytz
import logging
from config import CHANNEL_ID, BOT_TEXT

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def exampur_txt(app, message):
    try:
        start_time = datetime.now()
        
        # Initial message
        editable = await message.reply_text(
            ux.card(
                "🎯 EXAMPUR",
                "Login details in format me bhejo:\n"
                "1️⃣ ID*Password: <code>ID*Password</code>\n"
                "2️⃣ Token: <code>your_token</code>\n\n"
                "Example:\n"
                "<code>user@mail.com*pass123</code>\n"
                "<code>eyJhbGciOiJ...</code>"
            )
        )

        # Get login details
        input1 = await app.ask(message.chat.id, 
            ux.card(
                "🎯 EXAMPUR",
                "Login details in format me bhejo:\n"
                "1️⃣ ID*Password: <code>ID*Password</code>\n"
                "2️⃣ Token: <code>your_token</code>\n\n"
                "Example:\n"
                "<code>user@mail.com*pass123</code>\n"
                "<code>eyJhbGciOiJ...</code>"
            )
        )
        raw_text = input1.text
        await input1.delete()

        # Process login
        rwa_url = "https://auth.exampurcache.xyz/auth/login"
        hdr = {
            "appauthtoken": "no_token",
            "User-Agent": "Dart/2.15(dart:io)",
            "content-type": "application/json; charset=UTF-8",       
            "Accept-Encoding": "gzip",
            "content-length": "94",
            "host": "auth.exampurcache.xyz" 
        }

        try:
            if '*' in raw_text:
                # Login with ID*Password
                email, password = raw_text.split("*", 1)
                info = {
                    "phone_ext": "91",
                    "phone": "",
                    "email": email,
                    "password": password
                }
            else:
                # Direct token login
                token = raw_text
                hdr1 = {
                    "appauthtoken": token,
                    "User-Agent": "Dart/2.15(dart:io)",
                    "Accept-Encoding": "gzip",
                    "host": "auth.exampurcache.xyz"
                }

            if '*' in raw_text:
                scraper = cloudscraper.create_scraper()
                res = scraper.post(rwa_url, data=info).content
                output = json.loads(res)
                if 'data' not in output or 'authToken' not in output['data']:
                    await editable.edit_text(
                        ux.card("🎯 EXAMPUR", ux.fail("Login fail, credentials check karke dobara try karo"))
                    )
                    return
                token = output["data"]["authToken"]
                hdr1 = {
                    "appauthtoken": token,
                    "User-Agent": "Dart/2.15(dart:io)",
                    "Accept-Encoding": "gzip",
                    "host": "auth.exampurcache.xyz"
                }
        except Exception as e:
            await editable.edit_text(
                ux.card("🎯 EXAMPUR", ux.fail(f"Login fail: <code>{str(e)}</code>") + "\nCredentials check karke dobara try karo")
            )
            return

        try:
            # Fetch courses
            res1 = requests.get("https://auth.exampurcache.xyz/mycourses", headers=hdr1)
            if res1.status_code != 200:
                await editable.edit_text(
                    ux.card("🎯 EXAMPUR", ux.fail("Courses fetch nahi hue, login details check karo"))
                )
                return

            b_data = res1.json()['data']
            if not b_data:
                await editable.edit_text(
                    ux.card("🎯 EXAMPUR", ux.fail("Koi batch nahi mila"))
                )
                return

            # Format batch information
            batch_text = ""
            for data in b_data:
                batch_text += f"<code>{data['_id']}</code> - <b>{data['title']}</b> 💰\n\n"

            await editable.edit_text(
                ux.card("🎯 EXAMPUR BATCHES", ux.ok("Login successful") + f"\n\n{batch_text}")
            )
        except Exception as e:
            await editable.edit_text(
                ux.card("🎯 EXAMPUR", ux.fail(f"Courses fetch error: <code>{str(e)}</code>"))
            )
            return

        try:
            # Ask for batch selection
            input2 = await app.ask(
                message.chat.id,
                ux.card("🎯 EXAMPUR", "👉 Download ke liye Batch ID bhejo")
            )
            batch_id = input2.text.strip()
            await input2.delete()

            # Fetch subjects
            progress_msg = await message.reply_text(
                ux.card("🎯 EXAMPUR", ux.working(f"Batch start: <code>{batch_id}</code>"))
            )

            scraper = cloudscraper.create_scraper()
            html = scraper.get(f"https://auth.exampurcache.xyz/course_subject/{batch_id}", headers=hdr1).content
            output0 = json.loads(html)
            
            if 'data' not in output0:
                await progress_msg.edit_text(ux.card("🎯 EXAMPUR", ux.fail("Galat batch ID ya batch nahi mila")))
                return

            subjID = output0["data"]
            topic_ids = []
            for data in subjID:
                topic_ids.append(data["_id"])

            topic_ids_str = "&".join(topic_ids)
            
            # Ask for topic selection
            input4 = await app.ask(
                message.chat.id,
                ux.card(
                    "🎯 EXAMPUR",
                    "👉 Download ke liye Topics select karo\n\n"
                    f"Sabhi topics ke liye: <code>{topic_ids_str}</code>\n"
                    "Multiple IDs '&' se alag karke bhejo (jaise 1&2&3)"
                )
            )
            selected_topics = input4.text.strip()
            await input4.delete()

            # Process topics
            all_urls = []
            processed = 0
            total_topics = len(selected_topics.split('&'))
        except Exception as e:
            await message.reply_text(
                ux.card("🎯 EXAMPUR", ux.fail(f"Batch process error: <code>{str(e)}</code>") + "\nBatch ID check karke dobara try karo")
            )
            return

        try:
            for topic_id in selected_topics.split('&'):
                topic_id = topic_id.strip()
                
                await progress_msg.edit_text(
                    ux.card(
                        "🎯 EXAMPUR",
                        ux.working(f"{processed}/{total_topics} topics") + f"\n📂 {topic_id}\n🔗 Links: {len(all_urls)}"
                    )
                )

                # Fetch topic content
                res4 = requests.get(f"https://auth.exampurcache.xyz/course_material/chapter/{topic_id}/{batch_id}", headers=hdr1)
                if res4.status_code != 200:
                    continue

                chapters = res4.json().get('data', [])
                for chapter in chapters:
                    chapter_name = chapter.replace("(", "\\(").replace(")", "\\)")
                    res5 = requests.get(
                        f"https://auth.exampurcache.xyz/course_material/material/{topic_id}/{batch_id}/{chapter_name}",
                        headers=hdr1
                    )
                    if res5.status_code != 200:
                        continue

                    materials = res5.json().get('data', [])
                    for material in materials:
                        title = material.get('title', '')
                        url = material.get('video_link', '')
                        if url:
                            all_urls.append(f"{title}:{url}")

                processed += 1

            if not all_urls:
                await progress_msg.edit_text(ux.card("🎯 EXAMPUR", ux.fail("Selected topics me koi content nahi mila")))
                return

            # Save and send file
            end_time = datetime.now()
            duration = end_time - start_time
            minutes, seconds = divmod(duration.total_seconds(), 60)

            # Count content types
            video_count = sum(1 for url in all_urls if any(ext in url.lower() for ext in ['.mp4', '.m3u8', '.mpd']))
            pdf_count = sum(1 for url in all_urls if '.pdf' in url.lower())
            doc_count = sum(1 for url in all_urls if any(ext in url.lower() for ext in ['.doc', '.docx', '.ppt', '.pptx']))
            drm_count = sum(1 for url in all_urls if '.mpd' in url.lower())

            # Create and save file
            file_name = f"Exampur_{batch_id}_{int(start_time.timestamp())}.txt"
            with open(file_name, 'w', encoding='utf-8') as f:
                f.write('\n'.join(all_urls))

            # Prepare caption
            caption = ux.card(
                "🎯 EXAMPUR EXTRACTED",
                f"📱 App: Exampur\n"
                f"📚 Batch ID: {batch_id}\n"
                f"⏱ Time: {int(minutes):02d}:{int(seconds):02d}\n"
                f"📅 Date: {datetime.now(pytz.timezone('Asia/Kolkata')).strftime('%d-%m-%Y %H:%M:%S')} IST\n\n"
                f"📁 Total: {len(all_urls)}\n"
                f"🎬 Videos: {video_count}\n"
                f"📄 PDFs: {pdf_count}\n"
                f"📑 Docs: {doc_count}\n"
                f"🔐 Protected: {drm_count}\n\n"
                f"🚀 Extracted by: @{(await app.get_me()).username}\n"
                f"{BOT_TEXT}"
            )

            # Send file
            await message.reply_document(
                document=file_name,
                caption=caption,
                parse_mode="html"
            )

            # Cleanup
            try:
                os.remove(file_name)
            except:
                pass

            await progress_msg.edit_text(
                ux.card(
                    "🎯 EXAMPUR",
                    ux.ok("Extraction complete") + f"\n📚 Topics: {total_topics}\n📤 File bhej diya"
                )
            )
        except Exception as e:
            await message.reply_text(
                ux.card("🎯 EXAMPUR", ux.fail(f"Topics process error: <code>{str(e)}</code>") + "\nDobara try karo")
            )
            return
    except Exception as e:
        logger.error(f"Error in exampur_txt: {e}")
        await message.reply_text(
            ux.card("🎯 EXAMPUR", ux.fail(f"Error: <code>{str(e)}</code>") + "\nDobara try karo")
        )


