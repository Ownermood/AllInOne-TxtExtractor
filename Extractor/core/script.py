"""Message templates and media list for Extractor."""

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
**Hello** {},

**Welcome to the All-in-One TXT Extractor & Forwarder Bot.**
Use the buttons below or run direct commands (`/help` for full command list) to extract course links, generate `.txt` files, or forward channel messages.
"""

HELP_TXT = """
**Available Commands — All-in-One Extractor Bot**

**Core & AppX / Modern Extractors:**
• `/start` — Interactive extractor menu
• `/appx`, `/appxm`, `/apiv1`, `/appxotp`, `/getapi` — AppX v1–v4 & API Finder
• `/cp`, `/cpd` — Classplus extractors
• `/pw` — Physics Wallah
• `/cw` — Careerwill
• `/adda` — Adda247
• `/iq` — StudyIQ
• `/kd` — KD Campus / KD Live
• `/khan` — Khan GS
• `/exampur` — Exampur
• `/utk`, `/utkarsh` — Utkarsh
• `/my` — MyPathshala
• `/rgvikramjeet` — RG Vikramjeet

**Patched Legacy Extractors (txtExtractor-master):**
• `/txt` — Ankit With Rojgar / Last Exam / Mission Institute (Safe AES + Summary)
• `/e1` — E1 Coaching
• `/vidya` — Vidya Bihar
• `/ocean` — Ocean Gurukul
• `/winners` — The Winners Institute
• `/mgconcept` — Mgconcept
• `/samyak` — Samyak IAS

**Utilities & Admin:**
• `/forward` — Channel-to-channel safe message range forwarder
• `/broadcast`, `/bforward`, `/announce` — Owner broadcast tools
• `/add_premium`, `/remove_premium`, `/myplan`, `/chk_premium`, `/premium_users`
• `/stats`, `/log`, `/restart`, `/eval`, `/sh`
"""

FORCE_MSG = """
**Hey** {}

Please join the updates channel first, then send `/start` again.
"""

MODES_TXT = """
**Welcome to Mode Selection.**
Choose between **Login Mode** or **Without Login Mode**.
"""

CUSTOM_TXT = """
**WITHOUT LOGIN MODE**

Extract courses without login credentials (requires premium/owner access).
"""

MANUAL_TXT = """
**LOGIN MODE**

Choose an app below or use its slash command directly (`/help` for all commands).
"""

PLANS_TXT = """
**PREMIUM PLANS**

Contact the bot owner for premium access and plan activation.
"""

FREE_TXT = "**FREE TRIAL** — Contact admin for trial access."
BRONZE_TXT = "**BRONZE PLAN** — 7 Days"
SILVER_TXT = "**SILVER PLAN** — 15 Days"
GOLD_TXT = "**GOLD PLAN** — 30 Days"
OTHER_TXT = "**CUSTOM PLAN** — Contact the owner for custom duration."
PAYMENT_TXT = "**PAYMENT** — Contact the bot owner after payment."
