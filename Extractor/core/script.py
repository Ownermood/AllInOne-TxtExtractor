"""Modern, clean UI templates and A-to-Z command guides for AllInOne-TxtExtractor."""

import config
from config import ADMIN_BOT_USERNAME  # noqa: F401

IMG = [
    "https://graph.org/file/d81baf8451cf1627ae3f6-c819d31887f32db07d.jpg",
    "https://graph.org/file/b29c2581eab59309d72cf-86cea750f2e54d6798.jpg",
    "https://graph.org/file/37eae141246f30803c113-f2a0774fc851ca0562.jpg",
    "https://graph.org/file/4afaa8ad4b2f757bdf9d7-47d5f883ea944a498d.jpg",
    "https://graph.org/file/153308ce2d6f968e25965-d310556f3d191bcc62.jpg",
]

START_TXT = """
✨ **Welcome, {}!**

🤖 **All-in-One TXT Extractor & DRM Uploader Bot**

<blockquote>Everything in one place — extract course `.txt` lists from 25+ coaching apps, decrypt & upload videos/PDFs directly from `.txt`, convert batches to HTML/YouTube/TXT, or forward channel posts safely.</blockquote>

👇 **Choose a module from the dashboard below:**
"""

MODES_TXT = """
📥 **TXT EXTRACTORS HUB**

<blockquote>Choose between <b>Login Mode</b> (25+ coaching platforms) or <b>Without-Login Mode</b> (PW, AppX, Classplus).</blockquote>
"""

CUSTOM_TXT = """
🔏 **WITHOUT-LOGIN EXTRACTORS**

<blockquote>Extract batches without login credentials (Admin / Premium access).</blockquote>
"""

MANUAL_TXT = """
🔑 **LOGIN EXTRACTORS — PAGE 1 (POPULAR APPS)**

<blockquote>Tap any platform below to start extraction, or tap <b>More Apps (Page 2)</b> for additional coaching platforms.</blockquote>
"""

MORE_APPS_TXT = """
📚 **MORE COACHING EXTRACTORS — PAGE 2**

<blockquote>Patched coaching extractors with safe credential parsing, fixed URL queries, AES decryption & summary stats.</blockquote>
"""

UPLOADER_MENU_TXT = """
🎬 **TXT-TO-VIDEO / PDF DRM UPLOADER**

<blockquote>Send any <b>.txt batch file</b> or a <b>direct video/PDF URL</b> right here in private chat to automatically download & upload with quality selection, DRM decryption, thumbnail, watermark & auto-topic sorting!</blockquote>

• Use **⚙️ Uploader Settings** to configure quality (`144p`–`1080p`), caption style, thumbnail, watermark & platform tokens.
• Use `/stop` anytime to cancel an active upload or `/clean` to free temp storage.
"""

CONVERTERS_MENU_TXT = """
🧰 **CONVERTERS & YOUTUBE SUITE**

<blockquote>Convert batches to interactive HTML players, build `.txt` files from text or YouTube playlists, download YouTube audio, and manage cookies.</blockquote>

Tap a tool below to launch it immediately:
"""

TOOLS_MENU_TXT = """
📨 **FORWARDER, BROADCAST & UTILITIES**

<blockquote>Safely copy message ranges between channels, broadcast announcements to bot users, check your ID/plan, or monitor system stats.</blockquote>
"""

HELP_TXT = """
📖 **COMPLETE A–Z COMMANDS DIRECTORY**

**A–C**
• `/adda` — Adda247 Extractor
• `/add` / `/add_premium` — Add authorized/premium user (Admin)
• `/announce` — Forward announcement to all users (Admin)
• `/apiv1` / `/appx` / `/appxm` — AppX v1–v4 Extractors
• `/appxotp` — AppX OTP Login Extractor
• `/bforward` / `/broadcast` — Broadcast to bot users (Admin)
• `/broadusers` — List uploader broadcast users (Admin)
• `/chk_premium` — Check premium status
• `/clean` — Delete temporary downloaded media (Admin)
• `/cookies` / `/getcookies` — Set / fetch YouTube cookies
• `/cp` / `/cpd` — Classplus & Classplus Direct Extractors
• `/cw` — Careerwill Extractor

**E–M**
• `/e1` — E1 Coaching Extractor
• `/eval` / `/sh` — Owner shell/eval tools
• `/exampur` — Exampur Extractor
• `/forward` / `/cforward` — Safe Channel Range Forwarder
• `/getapi` — Search AppX API hosts
• `/help` — Show this A–Z command guide
• `/id` / `/info` — Show your Telegram ID & role
• `/iq` — StudyIQ Extractor
• `/kd` — KD Campus / KD Live Extractor
• `/khan` — Khan GS Extractor
• `/log` / `/logs` — Download bot log file (Admin)
• `/mgconcept` — Mgconcept Extractor
• `/my` — MyPathshala Extractor
• `/myplan` / `/plan` — View active subscription

**O–S**
• `/ocean` — Ocean Gurukul Extractor
• `/origin` / `/ologin` / `/odebug` — Origin / Graphy Extractor
• `/ping` / `/status` — System CPU, RAM, Disk & Uptime
• `/premium_users` / `/users` — List authorized users (Admin)
• `/pw` — Physics Wallah Extractor
• `/remove` / `/remove_premium` — Revoke user access (Admin)
• `/reset` / `/restart` — Restart bot process (Admin)
• `/rgvikramjeet` — RG Vikramjeet Extractor
• `/samyak` — Samyak IAS Extractor
• `/settings` — Interactive Uploader Settings Panel
• `/start` — Open Main A–Z Dashboard
• `/stats` — Bot user & premium statistics
• `/stop` — Cancel active download/upload

**T–Y**
• `/t2h` — Convert `.txt` batch to interactive HTML player
• `/t2t` — Convert pasted text into `.txt` file
• `/txt` — Patched RWA / Last Exam / Mission Extractor (Safe AES + Summary)
• `/upload` — Uploader quick guide (or send any `.txt` file directly!)
• `/utk` / `/utkarsh` — Utkarsh Extractor
• `/vidya` — Vidya Bihar Extractor
• `/winners` — The Winners Institute Extractor
• `/y2t` — Extract YouTube playlist/channel to `.txt`
• `/ytm` — Download YouTube audio as `.mp3`
"""

FORCE_MSG = """
**Hey** {}

Please join the updates channel first, then send `/start` again.
"""

PLANS_TXT = """
💳 **PREMIUM PLANS**

Contact the bot owner for premium access and plan activation.
"""

FREE_TXT = "**FREE TRIAL** — Contact admin for trial access."
BRONZE_TXT = "**BRONZE PLAN** — 7 Days"
SILVER_TXT = "**SILVER PLAN** — 15 Days"
GOLD_TXT = "**GOLD PLAN** — 30 Days"
OTHER_TXT = "**CUSTOM PLAN** — Contact the owner for custom duration."
PAYMENT_TXT = "**PAYMENT** — Contact the bot owner after payment."
