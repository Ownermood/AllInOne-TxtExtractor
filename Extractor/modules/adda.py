import requests
import json
import random
import uuid
import time
import asyncio
import io
import aiohttp
from pyrogram import Client, filters
import os
import requests
from Extractor import app
from Extractor.core import ux
from config import PREMIUM_LOGS, join,BOT_TEXT
from datetime import datetime
import pytz

india_timezone = pytz.timezone('Asia/Kolkata')
current_time = datetime.now(india_timezone)
time_new = current_time.strftime("%d-%m-%Y %I:%M %p")

@app.on_message(filters.command(["adda"]))
async def adda_command_handler(app, m):
    try:
        e_message = await app.ask(m.chat.id,
            ux.card(
                "🎯 ADDA 247",
                "ADDA 247 ki ID & Password is format me bhejo:\n"
                "<code>email*password</code>\n\n"
                "Example:\n"
                "<code>user@gmail.com*password123</code>"
            )
        )
        ap = e_message.text.strip()
        if "*" in ap:
            e, p = ap.split("*")
        else:
            await m.reply_text(
                ux.card("🎯 ADDA 247", ux.fail("Galat input, sahi format me details bhejo"))
            )
            return
        url = "https://userapi.adda247.com/login?src=aweb"
        data = {"email": e, "providerName": "email", "sec": p}
        headers = {
            "authority": "userapi.adda247.com",
            "Content-Type": "application/json",
            "X-Auth-Token": "fpoa43edty5",
            "X-Jwt-Token": ""
        }

        response = requests.post(url, json=data, headers=headers).json()
        jwt = response.get("jwtToken")
        if not jwt:
            await m.reply_text(ux.card("🎯 ADDA 247", ux.fail("Login fail, credentials check karo")))
            return

        headers["X-Jwt-Token"] = jwt
        packages = requests.get(
            "https://store.adda247.com/api/v2/ppc/package/purchased?pageNumber=0&pageSize=10&src=aweb",
            headers=headers
        ).json().get("data", [])

        if not packages:
            await m.reply_text(ux.card("🎯 ADDA 247", ux.fail("Koi purchased batch nahi mila")))
            return

        # Numbered text batch list (name + ID). User sends number, ID, or 'all'.
        pkg_lines = ""
        pkg_map = {}
        pkg_order = []
        for idx, package in enumerate(packages, start=1):
            pid = package.get("packageId")
            ptitle = (package.get("title", "") or "").replace('|', '_').replace('/', '_')
            if not pid or not ptitle:
                continue
            pkg_lines += f"{idx}. {ptitle}\n   🆔 <code>{pid}</code>\n"
            pkg_map[str(pid)] = ptitle
            pkg_order.append((pid, ptitle))

        if not pkg_order:
            await m.reply_text(ux.card("🎯 ADDA 247", ux.fail("Koi valid batch nahi mila")))
            return

        pick_msg = await app.ask(
            m.chat.id,
            ux.card(
                "🎯 ADDA 247 — BATCHES",
                pkg_lines + "\n" + ux.info(f"Number (1-{len(pkg_order)}), Package ID, ya <code>all</code> bhejo"),
            ),
        )
        pick = (pick_msg.text or "").strip()

        if pick.lower() == "all":
            selected = pkg_order
        elif pick.isdigit() and 1 <= int(pick) <= len(pkg_order):
            selected = [pkg_order[int(pick) - 1]]
        elif pick in pkg_map:
            selected = [(pick, pkg_map[pick])]
        else:
            await m.reply_text(ux.card("🎯 ADDA 247", ux.fail("Galat number/ID — dobara /adda bhejo")))
            return

        status = await m.reply_text(ux.card("🎯 ADDA 247", ux.working("Batch details la raha hoon…")))
        last_edit = 0.0
        total_pkg = len(selected)

        for p_idx, (package_id, package_title) in enumerate(selected, start=1):
            start = time.time()
            link_count = 0
            file_name = f"{package_id}_{package_title}.txt"
            with open(file_name, "w") as file:
                child_packages = requests.get(
                    f"https://store.adda247.com/api/v3/ppc/package/child?packageId={package_id}&category=ONLINE_LIVE_CLASSES&isComingSoon=false&pageNumber=0&pageSize=10&src=aweb",
                    headers=headers
                ).json().get("data", {}).get("packages", [])

                for child in child_packages:
                    child_id = child.get("packageId")
                    child_title = (child.get("title", "") or "").replace('|', '_').replace('/', '_')
                    if not child_id or not child_title:
                        continue  # Skip if child ID or title is missing

                    now = time.monotonic()
                    if now - last_edit >= 3:
                        try:
                            await status.edit_text(ux.card(
                                "🎯 ADDA 247",
                                ux.working(f"Batch {p_idx}/{total_pkg} · {package_title}")
                                + f"\n📂 {child_title}\n🔗 Links: {link_count}",
                            ))
                            last_edit = now
                        except Exception:
                            pass

                    online_classes = requests.get(
                        f"https://store.adda247.com/api/v1/my/purchase/OLC/{child_id}?src=aweb",
                        headers=headers
                    ).json().get("data", {}).get("onlineClasses", [])

                    for online_class in online_classes:
                        class_name = online_class.get("name", "").replace('|', '_').replace('/', '_')
                        if not class_name:
                            continue  # Skip if class name is missing

                        # Handle PDF URL
                        pdf_file = online_class.get("pdfFileName")
                        if pdf_file:
                            pdf_link = f"https://store.adda247.com/{pdf_file}"
                            file.write(f"{class_name}:{pdf_link}\n")
                            link_count += 1

                        # Handle Video URL
                        video_url = online_class.get("url")
                        if video_url:
                            try:
                                video_response = requests.get(
                                    f"https://videotest.adda247.com/file?vp={video_url}&pkgId={child_id}&isOlc=true",
                                    headers=headers
                                ).text
                                for line in video_response.split('\n'):
                                    if "480p30playlist.m3u8" in line:
                                        stream_url = line.replace('/updated', '/demo/updated')
                                        file.write(f"{class_name}:{stream_url}\n")
                                        link_count += 1
                            except Exception:
                                continue  # Skip if video URL fails to fetch

            if os.path.getsize(file_name) > 0:
                end = time.time()
                elapsed_time = end-start
                mention = f'<a href="tg://user?id={m.from_user.id}">{m.from_user.first_name}</a>'
                caption = ux.card(
                    "🎯 ADDA 247 EXTRACTED",
                    f"📱 App: ADDA 247\n"
                    f"📚 Batch: {package_title}\n"
                    f"📅 Date: {time_new} IST\n"
                    f"⌛ Time: {elapsed_time:.1f}s\n"
                    f"🔗 Links: {link_count}\n"
                    f"🔗 Join: {join}\n"
                    f"{ux.LINE}\n"
                    f"🚀 Extracted by: {ux.credit_link()}"
                )
                await m.reply_document(file_name, caption=caption)
                await app.send_document(PREMIUM_LOGS, file_name, caption=caption)

            os.remove(file_name)

        try:
            await status.edit_text(
                ux.card("🎯 ADDA 247", ux.ok(f"Ho gaya · {total_pkg} batch") + "\n📤 File bhej diya")
            )
        except Exception:
            pass

    except requests.exceptions.RequestException as req_err:
        await m.reply_text(ux.card("🎯 ADDA 247", ux.fail(f"Request error: {str(req_err)}")))
    except Exception as err:
        await m.reply_text(ux.card("🎯 ADDA 247", ux.fail(f"Error: {str(err)}")))
