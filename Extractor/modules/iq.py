import requests 
import datetime, pytz, re, aiofiles, subprocess, os, base64, io
import aiohttp
import aiofiles
import os
import server 
from pyrogram import Client, filters
from pyrogram.types import Message
from Extractor import app
from Extractor.core import ux
from config import PREMIUM_LOGS, join


async def fetchs(url, json=None, headers=None):
    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=json, headers=headers) as response:
            return await response.json()

async def login(app, m, all_urls, start_time, bname, batch_id, app_name, price=None, start_date=None, imageUrl=None):
    bname = await sanitize_bname(bname)
    file_path = f"{bname}.txt"
    local_time = datetime.datetime.now(pytz.timezone('Asia/Kolkata'))
    end_time = datetime.datetime.now()
    duration = end_time - start_time
    minutes, seconds = divmod(duration.total_seconds(), 60)
    
    # Count content types
    all_text = "\n".join(all_urls)
    video_count = len(re.findall(r'\.(m3u8|mpd|mp4)', all_text))
    pdf_count = len(re.findall(r'\.pdf', all_text))
    drm_count = len(re.findall(r'\.(videoid|mpd|testbook)', all_text))
    doc_count = len(re.findall(r'\.(doc|docx|ppt|pptx)', all_text))
    
    # Format according to theme.md
    caption = ux.card(
        "🎯 STUDY IQ EXTRACTED",
        f"📱 App: Study IQ\n"
        f"📚 Batch: {bname} (ID: {batch_id})\n"
        f"⏱ Time: {int(minutes):02d}:{int(seconds):02d}\n"
        f"📅 Date: {local_time.strftime('%d-%m-%Y %H:%M:%S')} IST\n\n"
        f"📁 Total: {len(all_urls)}\n"
        f"🎬 Videos: {video_count}\n"
        f"📄 PDFs: {pdf_count}\n"
        f"📑 Docs: {doc_count}\n"
        f"🔐 Protected: {drm_count}\n\n"
        f"🚀 Extracted by: @{(await app.get_me()).username}"
    )
    
    async with aiofiles.open(file_path, 'w', encoding='utf-8') as f:
        await f.writelines([url + '\n' for url in all_urls])
    copy = await m.reply_document(document=file_path, caption=caption, parse_mode="html")
    await app.send_document(PREMIUM_LOGS, file_path, caption=caption, parse_mode="html")

async def sanitize_bname(bname, max_length=50):
    bname = re.sub(r'[\\/:*?"<>|\t\n\r]+', '', bname).strip()
    if len(bname) > max_length:
        bname = bname[:max_length]
    return bname

@app.on_message(filters.command(["iq"]))
async def handle_iq_logic(app, m):
    try:
        # Initial login message
        editable = await m.reply_text(
            ux.card(
                "🎯 STUDY IQ",
                "Login ke liye Phone Number bhejo, ya saved Token bhejo.\n\n"
                "📱 Phone: <code>10-digit number</code>\n"
                "🔑 Token: <code>your_saved_token</code>\n\n"
                "👉 Token se bina OTP ke turant login hota hai."
            )
        )

        input1: Message = await app.listen(chat_id=m.chat.id)
        await input1.delete()
        raw_text1 = input1.text.strip()
        logged_in = False

        if raw_text1.isdigit():
            # Phone number login
            phNum = raw_text1.strip()
            master0 = await fetchs(f"https://www.studyiq.net/api/web/userlogin", json={"mobile": phNum})
            msg = master0.get('msg')
            
            if master0['data']:
                user_id = master0.get('data', {}).get('user_id')
                await editable.edit_text(
                    ux.card("🎯 STUDY IQ", ux.ok(f"OTP bhej diya <code>{phNum}</code> par") + "\n👉 OTP yahan bhejo")
                )
            else:
                await editable.edit_text(
                    ux.card("🎯 STUDY IQ", ux.fail(f"Login fail: {msg}") + "\nNumber check karke dobara try karo")
                )
                return
        
            input2 = await app.listen(chat_id=m.chat.id)
            raw_text2 = input2.text.strip()
            otp = raw_text2
            await input2.delete()
            
            data = {
                "user_id": user_id,
                "otp": otp
            }

            master1 = await fetchs(f"https://www.studyiq.net/api/web/web_user_login", json=data)
            msg = master1.get('msg')
            
            if master1['data']:  
                token = master1.get('data', {}).get('api_token')
                if token:
                    await editable.edit_text(
                        ux.card("🎯 STUDY IQ", ux.ok("Login successful") + f"\n🔑 Token:\n<code>{token}</code>\n👉 Agli baar ke liye save kar lo")
                    )
                    logged_in = True
                else:
                    await editable.edit_text(
                        ux.card("🎯 STUDY IQ", ux.fail(f"Login fail: {msg}") + "\nSahi OTP ke sath dobara try karo")
                    )
                    return
        else:
            token = raw_text1.strip()
            logged_in = True

        if logged_in:
            headers = {
                "Authorization": f"Bearer {token}",
            }
            
            # Fetch courses
            json_master2 = server.get("https://backend.studyiq.net/app-content-ws/api/v1/getAllPurchasedCourses?source=WEB", headers=headers)
            
            if not json_master2['data']:
                await editable.edit_text(
                    ux.card("🎯 STUDY IQ", ux.fail("Koi batch nahi mila, aapke paas koi paid/free batch nahi hai"))
                )
                return

            # Format batch information
            Batch_ids = []
            batch_text = ""
            
            for course in json_master2["data"]:
                batch_id = course['courseId']
                name = course['courseTitle']
                batch_text += f"<code>{batch_id}</code> - <b>{name}</b> 💰\n\n"
                Batch_ids.append(str(batch_id))

            # Show available batches
            await editable.edit_text(
                ux.card("🎯 STUDY IQ BATCHES", ux.ok("Login successful") + f"\n\n{batch_text}")
            )

            # Ask for batch selection
            Batch_ids_str = '&'.join(Batch_ids)
            editable1 = await m.reply_text(
                ux.card(
                    "🎯 STUDY IQ",
                    "👉 Download ke liye Batch ID bhejo\n\n"
                    f"Sabhi batches ke liye: <code>{Batch_ids_str}</code>\n"
                    "Multiple IDs '&' se alag karke bhejo"
                )
            )

            input4 = await app.listen(chat_id=m.chat.id)
            await input4.delete()
            await editable.delete()
            await editable1.delete()

            if "&" in input4.text:
                batch_ids = input4.text.split('&')
            else:
                batch_ids = [input4.text]

            for batch_id in batch_ids:
                start_time = datetime.datetime.now()
                progress_msg = await m.reply_text(
                    ux.card("🎯 STUDY IQ", ux.working(f"Batch start kar rahe hain: <code>{batch_id}</code>"))
                )

                if batch_id:
                    master3 = server.get(f"https://backend.studyiq.net/app-content-ws/v1/course/getDetails?courseId={batch_id}&languageId=", headers=headers)
                    bname = master3.get("courseTitle", "").replace(' || ', '').replace('|', '')
                    
                    if not bname:
                        await progress_msg.edit_text(ux.card("🎯 STUDY IQ", ux.fail("Galat batch ID ya batch nahi mila")))
                        continue

                    all_urls = []
                    T_slug = "&".join([str(item.get("contentId")) for item in master3['data']])
                    content_id = T_slug.split('&')

                    for t_id in content_id:
                        topicname = next((x.get('name') for x in master3['data'] if x.get('contentId') == int(t_id)), None)
                        try:
                            await progress_msg.edit(ux.card("🎯 STUDY IQ", ux.working(f"Likh rahe hain: {topicname}")))
                        except Exception as e:
                            print(f"Error occurred while editing topic name: {e}")

                        parent_data = server.get(f"https://backend.studyiq.net/app-content-ws/v1/course/getDetails?courseId={batch_id}&languageId=&parentId={t_id}", headers=headers)
                        subFolderOrderId = [item.get("subFolderOrderId") for item in parent_data['data']]

                        if all(sub_folder_order_id is None for sub_folder_order_id in subFolderOrderId):
                            for video_item in parent_data['data']:
                                url = video_item.get('videoUrl')
                                name = video_item.get('name')
                                if url is not None:
                                    if url.endswith(".mpd"):
                                        cc = f"[{topicname}]-{name}:{url}"
                                    else:
                                        cc = f"[{topicname}]-{name}:{url}"
                                    
                                    all_urls.append(cc)
                                contentIdy = video_item.get('contentId')
                                response = await fetchs(f"https://backend.studyiq.net/app-content-ws/api/lesson/data?lesson_id={contentIdy}&courseId={batch_id}", headers=headers)
                                for option in response['options']:
                                    if option.get('urls'):
                                        for url_data in option['urls']:
                                            if 'name' in url_data:
                                                name = url_data['name']
                                                url = url_data['url']
                                                cc = f"[Notes] - {name}: {url}"
                                            
                                                all_urls.append(cc)

                        else:
                            T_slug = "&".join([str(item.get("contentId")) for item in parent_data['data']])
                            content_idx = T_slug.split('&')

                            for p_id in content_idx:
                                course_title = next((x.get('name') for x in parent_data['data'] if x.get('contentId') == int(p_id)), None)
                                video = server.get(f"https://backend.studyiq.net/app-content-ws/v1/course/getDetails?courseId={batch_id}&languageId=&parentId={t_id}/{p_id}", headers=headers)
                                for video_item in video['data']:
                                    url = video_item.get('videoUrl')
                                    name = video_item.get('name')
                                    if url is not None:
                                        if url.endswith(".mpd"):
                                            cc = f"[{course_title}]-{name}:{url}"
                                        else:
                                            cc = f"[{course_title}]-{name}:{url}"
                                    
                                        all_urls.append(cc)
                                    contentIdx = video_item.get('contentId')
                                    response = await fetchs(f"https://backend.studyiq.net/app-content-ws/api/lesson/data?lesson_id={contentIdx}&courseId={batch_id}", headers=headers)
                                    for option in response['options']:
                                        if option.get('urls'):
                                            for url_data in option['urls']:
                                                if 'name' in url_data:
                                                    name = url_data['name']
                                                    url = url_data['url']
                                                    cc = f"[Notes] - {name}: {url}"    
                                                    all_urls.append(cc)
                    await progress_msg.edit(ux.card("🎯 STUDY IQ", ux.ok("Links likh diye")))
                    await progress_msg.delete()
                    if all_urls:
                        await login(app, m, all_urls, start_time, bname, batch_id, app_name="Study IQ", price=None, start_date=None, imageUrl=None)
                    else:
                        await progress_msg.edit(ux.card("🎯 STUDY IQ", ux.fail("Koi URL nahi mila")))

    except Exception as e:
        await m.reply_text(
            ux.card("🎯 STUDY IQ", ux.fail(f"Error: <code>{str(e)}</code>") + "\nDobara try karo")
        )


    
