import aiohttp
import asyncio
import json
from Extractor import app
from pyrogram import filters
import requests
from config import CHANNEL_ID
log_channel = CHANNEL_ID

@app.on_message(filters.command(["appxotp"]))
async def send_otpp(app, message):
    api = await app.ask(message.chat.id, text="SEND APPX API\n\n✅ Example:\ntcsexamzoneapi.classx.co.in")
    api_txt = api.text
    name = api_txt.split('.')[0].replace("api", "") if api else api_txt.split('.')[0]
    if "api" in api_txt:
        await send_otp(app, message, api_txt, name)
    else:
        await app.send_message(message.chat.id, "INVALID INPUT IF YOU DONT KNOW API GO TO FIND API OPTION")
        
async def send_otp(app, message, api, name):
    api_base = api if api.startswith(("http://", "https://")) else f"https://{api}"
    input1 = await app.ask(message.chat.id, text="SEND MOBILE NUMBER.")
    mobile = input1.text.strip()
    url = f"{api_base}/get/sendotp?phone={mobile}"
    headers = {
        "Client-Service": "Appx",
        "Auth-Key": "appxapi",
        "source": "website"
    }
    

    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers) as response:
            response_json = await response.json(content_type=None)

            if response_json.get("status") == 200:
                await app.send_message(message.chat.id, text="✅ OTP sent successfully.")
                await verify_otp(app, message, api_base, mobile)
                return True
            else:
                err = response_json.get("message") or response_json.get("msg") or "Failed to send OTP"
                await app.send_message(message.chat.id, text=f"❌ Failed to send OTP: `{err}`")
                return False


async def verify_otp(app, message, api_base, mobile):
    input2 = await app.ask(message.chat.id, text="Enter your OTP:")
    otp = (input2.text or "").strip()
    url = f"{api_base}/get/otpverify?useremail={mobile}&otp={otp}&device_id=WebBrowser17267591437616qmd1cxx313&mydeviceid=&mydeviceid2="
    headers = {
        "Client-Service": "Appx",
        "Auth-Key": "appxapi",
        "source": "website"
    }

    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers) as response:
            response_json = await response.json(content_type=None)
            user_block = response_json.get("user") or response_json.get("data") or {}

            if response_json.get("status") == 200 and isinstance(user_block, dict) and user_block.get("token"):
                token = user_block["token"]
                dl = f"Login With {mobile}\n\nToken for {api_base}\n`{token}`"
                await message.reply_text(f"✅ Token for {api_base}\n\n`{token}`")
                if log_channel:
                    try:
                        await app.send_message(log_channel, dl)
                    except Exception:
                        pass
            else:
                err = response_json.get("message") or response_json.get("msg") or "Invalid OTP"
                await app.send_message(message.chat.id, text=f"❌ Login failed: `{err}`")


    
