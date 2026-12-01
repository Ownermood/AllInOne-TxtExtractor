"""Modern, fast, well-organized UI templates for AllInOne-TxtExtractor."""

import config
from config import ADMIN_BOT_USERNAME  # noqa: F401

IMG = [
    "https://graph.org/file/d81baf8451cf1627ae3f6-c819d31887f32db07d.jpg",
]

START_TXT = """
✨ **All-in-One TXT Downloader & TXT Uploader**
━━━━━━━━━━━━━━━━━━━━━━━
👋 Welcome, **{}**
🛡️ Role: **{}**

<blockquote>Dono tools bilkul alag-alag sections me hain taaki koi confusion na ho:</blockquote>

• **📥 TXT Downloader (Extractor)** — Coaching apps se `.txt` file nikalo (Login & No-Login dono)
• **🎬 TXT Uploader & DRM** — `.txt` file se videos/PDFs download & Telegram par upload karo

👇 **Apna section select karo:**
"""

START_EXTRACTOR_TXT = """
📥 **TXT DOWNLOADER (EXTRACTOR) BOT**
━━━━━━━━━━━━━━━━━━━━━━━
👋 Welcome, **{}**
🛡️ Role: **{}**

<blockquote>Sirf course `.txt` extraction mode active hai — Login, No-Login, AppX 1000+ Directory, Find API, aur Origin/Graphy.</blockquote>

👇 **Select extraction mode:**
"""

START_UPLOADER_TXT = """
🎬 **TXT UPLOADER & DRM BOT**
━━━━━━━━━━━━━━━━━━━━━━━
👋 Welcome, **{}**
🛡️ Role: **{}**

<blockquote>Sirf `.txt` uploader mode active hai — koi bhi `.txt` file ya direct link bhejo, bot DRM videos/PDFs download karke upload karega.</blockquote>

👇 **Uploader controls:**
"""

DOWNLOADER_HUB_TXT = """
📥 **TXT DOWNLOADER (EXTRACTOR HUB)**
━━━━━━━━━━━━━━━━━━━━━━━
<blockquote>Yahan sirf `.txt` nikalne wale saare options hain — Login wale alag aur Without-Login wale alag:</blockquote>

• **🔑 Login Extractors** — AppX, PW, Classplus, 49 Coaching Apps (OTP / ID*Pass / Token + Auto-Save)
• **🔓 No-Login Extractors** — PW / AppX / ClassPlus without login
• **📓 AppX 1000+ List & Find API** — Kisi bhi AppX app ka API host dhundo aur extract karo
• **🔐 Origin / Graphy** — Graphy / Origin courses extractor
"""

EXTRACTORS_HUB_TXT = """
🔑 **LOGIN TXT EXTRACTORS**
━━━━━━━━━━━━━━━━━━━━━━━
<blockquote>Login once (Mobile OTP / ID*Password / Token) — your session auto-saves so you can extract unlimited `.txt` files without re-logging in!</blockquote>

• **🔥 Popular Apps** — AppX, PW, Classplus, CW, Adda, StudyIQ, KD, Utkarsh, Khan, Exampur, MyPathshala
• **📚 49 Coaching Apps (A–Z)** — YesOfficer, RWA, Parmar SSC, RG Vikramjeet, Winners, Ocean, E1, Vidya Bihar & 40+ more
• **🔮 AppX v1–v4 & OTP** — Direct engine picker + OTP login
• **📓 AppX 1000+ Directory** — Browse all AppX institutes A–Z
"""

POPULAR_APPS_TXT = """
🔥 **POPULAR LOGIN EXTRACTORS**
━━━━━━━━━━━━━━━━━━━━━━━
<blockquote>Tap any platform below to login (or auto-resume saved session) and extract `.txt`:</blockquote>
"""

COACHING_APPS_TXT = """
📚 **49 COACHING APPS — LOGIN MODE (A–Z | Page {}/{})**
━━━━━━━━━━━━━━━━━━━━━━━
<blockquote>Tap any coaching app below — supports Mobile OTP, ID*Password, Direct Token & Auto-Saved Sessions:</blockquote>
"""

WITHOUT_LOGIN_TXT = """
🔓 **WITHOUT-LOGIN TXT EXTRACTORS**
━━━━━━━━━━━━━━━━━━━━━━━
<blockquote>Extract course `.txt` files without entering your mobile number or password (Admin / Premium access):</blockquote>

• **⚡ Physics Wallah (No Login)**
• **🔮 AppX (No Login)**
• **🎯 ClassPlus (No Login)**
"""

APPX_VERSION_TXT = """
🔮 **APPX EXTRACTOR VERSIONS**
━━━━━━━━━━━━━━━━━━━━━━━
<blockquote>Pick the AppX engine version or browse the A–Z AppX institute list:</blockquote>

• **v4 (Recommended)** — Latest AppX multi-mode extractor
• **v3 / v2 / v1** — Legacy API compatibility engines
• **AppX OTP** — Login directly using phone OTP
"""

UPLOADER_MENU_TXT = """
🎬 **TXT UPLOADER & DRM ENGINE**
━━━━━━━━━━━━━━━━━━━━━━━
<blockquote>Send any <b>.txt file</b> or <b>direct video/PDF URL</b> in this chat to auto-download & upload with DRM decryption, custom thumbnail, watermark & auto-topic sorting.</blockquote>

👇 **Quick Controls:**
"""

CONVERTERS_MENU_TXT = """
🧰 **CONVERTERS & YOUTUBE SUITE**
━━━━━━━━━━━━━━━━━━━━━━━
<blockquote>Convert `.txt` batches into interactive HTML players, create `.txt` from plain text or YouTube playlists, or download YouTube MP3 audio:</blockquote>
"""

TOOLS_MENU_TXT = """
📨 **FORWARDER & USER TOOLS**
━━━━━━━━━━━━━━━━━━━━━━━
<blockquote>Copy message ranges safely between channels, check your ID/subscription, or view live system status:</blockquote>
"""

ADMIN_MENU_TXT = """
👑 **ADMIN CONTROL PANEL**
━━━━━━━━━━━━━━━━━━━━━━━
<blockquote>Manage bot users, view stats, inspect logs, clean temporary media, or restart the bot:</blockquote>
"""

BROADCAST_GUIDE_TXT = """
📢 **BROADCAST COMMANDS (ADMIN)**
━━━━━━━━━━━━━━━━━━━━━━━
Reply to any post/message with one of these commands:

• `/broadcast` — Copy message to all bot users
• `/bforward` — Forward message to all bot users
• `/announce` — Announcement forward to all users
• `/broadusers` — List uploader DB users
"""

USER_MGMT_GUIDE_TXT = """
👥 **USER & PLAN MANAGEMENT (ADMIN)**
━━━━━━━━━━━━━━━━━━━━━━━
• `/add <user_id> <days>` — Grant uploader access
• `/remove <user_id>` — Revoke uploader access
• `/users` — List uploader authorized users
• `/add_premium <user_id> <time>` — Add extractor premium (e.g. `30 day`)
• `/remove_premium <user_id>` — Remove extractor premium
• `/premium_users` — List extractor premium users
"""

HELP_TXT = """
📖 **COMPLETE A–Z COMMANDS DIRECTORY**
━━━━━━━━━━━━━━━━━━━━━━━

**A–C**
• `/adda` — Adda247 Extractor
• `/add` / `/add_premium` — Add user/premium (Admin)
• `/announce` — Announce to all users (Admin)
• `/apiv1` / `/appx` / `/appxm` — AppX v1–v4 Extractors
• `/appxotp` — AppX OTP Extractor
• `/bforward` / `/broadcast` — Broadcast tools (Admin)
• `/clean` — Clean temp files (Admin)
• `/cookies` / `/getcookies` — YouTube cookies
• `/cp` / `/cpd` — Classplus & Direct Extractors
• `/cw` — Careerwill Extractor

**E–M**
• `/e1` — E1 Coaching Extractor
• `/eval` / `/sh` — Owner shell/eval
• `/exampur` — Exampur Extractor
• `/forward` / `/cforward` — Safe Channel Range Forwarder
• `/getapi` — Search AppX API hosts
• `/help` — Show this A–Z list
• `/id` / `/info` — Your Telegram ID & account info
• `/iq` — StudyIQ Extractor
• `/kd` — KD Campus / KD Live
• `/khan` — Khan GS Extractor
• `/log` / `/logs` — Download bot logs (Admin)
• `/mgconcept` — Mgconcept Extractor
• `/my` — MyPathshala Extractor
• `/myplan` / `/plan` — Your active plan

**O–S**
• `/ocean` — Ocean Gurukul Extractor
• `/origin` / `/ologin` / `/odebug` — Origin / Graphy
• `/ping` / `/status` — System CPU, RAM, Disk, Uptime
• `/premium_users` / `/users` — Authorized users (Admin)
• `/pw` — Physics Wallah Extractor
• `/remove` / `/remove_premium` — Remove access (Admin)
• `/reset` / `/restart` — Restart bot (Admin)
• `/rgvikramjeet` — RG Vikramjeet Extractor
• `/samyak` — Samyak IAS Extractor
• `/settings` — Uploader Settings UI
• `/start` — Open Main Dashboard
• `/stats` — Bot statistics
• `/stop` — Stop active upload

**T–Y**
• `/t2h` — TXT → Interactive HTML Player
• `/t2t` — Text → `.txt` File
• `/txt` — Patched RWA / LastExam / Mission Extractor
• `/upload` — Uploader guide (or send `.txt` directly)
• `/utk` / `/utkarsh` — Utkarsh Extractor
• `/vidya` — Vidya Bihar Extractor
• `/winners` — The Winners Institute Extractor
• `/y2t` — YouTube → `.txt`
• `/ytm` — YouTube → `.mp3`
"""

FORCE_MSG = """
🔒 **Channel Membership Required**
━━━━━━━━━━━━━━━━━━━━━━━
Hey **{}**, please join the updates channel first and then tap `/start` again.
"""

# Backward-compatible aliases
MODES_TXT = EXTRACTORS_HUB_TXT
CUSTOM_TXT = WITHOUT_LOGIN_TXT
MANUAL_TXT = POPULAR_APPS_TXT
MORE_APPS_TXT = COACHING_APPS_TXT
PLANS_TXT = "💳 **PREMIUM PLANS**\n━━━━━━━━━━━━━━━━━━━━━━━\nContact the bot owner for premium access."
FREE_TXT = "**FREE TRIAL** — Contact admin for trial access."
BRONZE_TXT = "**BRONZE PLAN** — 7 Days"
SILVER_TXT = "**SILVER PLAN** — 15 Days"
GOLD_TXT = "**GOLD PLAN** — 30 Days"
OTHER_TXT = "**CUSTOM PLAN** — Contact the owner for custom duration."
PAYMENT_TXT = "**PAYMENT** — Contact the bot owner after payment."
