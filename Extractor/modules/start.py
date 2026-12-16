"""Fast, modern, button-driven A-to-Z UI & callback router for AllInOne-TxtExtractor.

Design optimizations:
- Zero slow remote photo downloads on /start (instant text dashboard; optional BOT_PHOTO_URL).
- Pre-built InlineKeyboardMarkup menus (zero per-click allocation).
- RAM-cached `appxapis.json` A-to-Z index with safe short `appidx_<n>` callback IDs.
- Immediate `query.answer()` on every callback to remove Telegram spinner latency.
- Full button coverage for every extractor, uploader control, converter, forwarder, and admin tool.
"""

import json
import os
from pyrogram import Client, filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

import config
from Extractor import LOGGER, app
from Extractor.core import script
from Extractor.core.func import chk_user, subscribe

# ── Cached AppX A–Z Directory (loaded once into RAM for 0ms lookups) ──────────
_APPX_LIST: list[dict] = []
_APPX_BY_LETTER: dict[str, list[tuple[int, dict]]] = {}


def _load_appx_cache() -> None:
    global _APPX_LIST, _APPX_BY_LETTER
    if _APPX_LIST:
        return
    json_path = "appxapis.json"
    if not os.path.exists(json_path):
        json_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "appxapis.json"))
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        raw.sort(key=lambda x: str(x.get("name", "")).lower())
        _APPX_LIST = raw
        by_letter: dict[str, list[tuple[int, dict]]] = {}
        for idx, item in enumerate(raw):
            name = str(item.get("name", "")).strip()
            if not name:
                continue
            first = name[0].upper()
            by_letter.setdefault(first, []).append((idx, item))
        _APPX_BY_LETTER = by_letter
    except Exception:
        _APPX_LIST = []
        _APPX_BY_LETTER = {}


_load_appx_cache()


def _is_admin(user_id: int) -> bool:
    return bool(user_id and (user_id == config.OWNER_ID or user_id in config.ADMINS or user_id in config.SUDO_USERS))


# ── Pre-built Modern Inline Keyboards (Cleanly Separated: Downloader vs Uploader) ─
_MAIN_MENU_ROWS = [
    [
        InlineKeyboardButton("📥 Extractor", callback_data="menu_downloader_hub_"),
        InlineKeyboardButton("📤 Upload", callback_data="menu_uploader_"),
    ],
    [
        InlineKeyboardButton("📨 Tools", callback_data="menu_tools_"),
        InlineKeyboardButton("📖 Help", callback_data="menu_az_"),
    ],
]
MAIN_MENU_KB = InlineKeyboardMarkup(_MAIN_MENU_ROWS)
MAIN_MENU_ADMIN_KB = InlineKeyboardMarkup(
    _MAIN_MENU_ROWS + [[InlineKeyboardButton("👑 Admin Panel", callback_data="menu_admin_")]]
)

_DOWNLOADER_HUB_ROWS = [
    [
        InlineKeyboardButton("🔥 Popular Apps", callback_data="manual_"),
        InlineKeyboardButton("📚 All Coaching", callback_data="cpage_0"),
    ],
    [
        InlineKeyboardButton("🔐 Origin / Graphy", callback_data="og_open"),
        InlineKeyboardButton("🔓 No-Login", callback_data="custom_"),
    ],
    [InlineKeyboardButton("🔍 Find AppX API", callback_data="findapi_")],
]
DOWNLOADER_HUB_KB = InlineKeyboardMarkup(
    _DOWNLOADER_HUB_ROWS + [[InlineKeyboardButton("🏠 Main Menu", callback_data="home_")]]
)
EXTRACTOR_ONLY_KB = InlineKeyboardMarkup(
    _DOWNLOADER_HUB_ROWS + [[InlineKeyboardButton("📨 Forwarder & Tools", callback_data="menu_tools_")]]
)
EXTRACTOR_ONLY_ADMIN_KB = InlineKeyboardMarkup(
    _DOWNLOADER_HUB_ROWS
    + [
        [
            InlineKeyboardButton("📨 Forwarder & Tools", callback_data="menu_tools_"),
            InlineKeyboardButton("👑 Admin Panel", callback_data="menu_admin_"),
        ]
    ]
)

_UPLOADER_ONLY_ROWS = [
    [
        InlineKeyboardButton("📤 Upload .TXT / URL", callback_data="cmd_upload_"),
        InlineKeyboardButton("⚙️ Full Settings", callback_data="setttings"),
    ],
    [
        InlineKeyboardButton("🎞️ Video Quality", callback_data="quality_command"),
        InlineKeyboardButton("🖼️ Thumbnail", callback_data="thummbnail_command"),
    ],
    [
        InlineKeyboardButton("💧 Watermark", callback_data="wattermark_command"),
        InlineKeyboardButton("🔑 Platform Tokens", callback_data="set_token_command"),
    ],
    [
        InlineKeyboardButton("🧰 HTML / YT / TXT", callback_data="menu_converters_"),
        InlineKeyboardButton("📨 Forwarder & Tools", callback_data="menu_tools_"),
    ],
    [
        InlineKeyboardButton("🛑 Stop Upload", callback_data="cmd_stop_"),
        InlineKeyboardButton("🧹 Clean Temp", callback_data="cmd_clean_"),
    ],
]
UPLOADER_ONLY_KB = InlineKeyboardMarkup(_UPLOADER_ONLY_ROWS)
UPLOADER_ONLY_ADMIN_KB = InlineKeyboardMarkup(
    _UPLOADER_ONLY_ROWS + [[InlineKeyboardButton("👑 Admin Panel", callback_data="menu_admin_")]]
)


def _main_kb(user_id: int) -> InlineKeyboardMarkup:
    mode = getattr(config, "BOT_MODE", "all")
    admin = _is_admin(user_id)
    if mode == "extractor":
        return EXTRACTOR_ONLY_ADMIN_KB if admin else EXTRACTOR_ONLY_KB
    if mode == "uploader":
        return UPLOADER_ONLY_ADMIN_KB if admin else UPLOADER_ONLY_KB
    return MAIN_MENU_ADMIN_KB if admin else MAIN_MENU_KB


def _start_text(mention: str, role: str) -> str:
    mode = getattr(config, "BOT_MODE", "all")
    if mode == "extractor":
        return script.START_EXTRACTOR_TXT.format(mention, role)
    if mode == "uploader":
        return script.START_UPLOADER_TXT.format(mention, role)
    return script.START_TXT.format(mention, role)

# ── 49 Curated Coaching Apps (A–Z, merged from TXT-EXTRACTOR-main) ────────────
# Format: (Display Label, API Host, Engine Version)
CURATED_COACHING_APPS: list[tuple[str, str, str]] = [
    ("Acharya Classes", "acharyaclassesapi.classx.co.in", "v3"),
    ("Achievers Academy", "achieversacademyapi.classx.co.in", "v3"),
    ("Aman Sir English", "amansirenglishapi.classx.co.in", "v2"),
    ("Anil Sir ITI", "anilsiritiapi.classx.co.in", "v3"),
    ("App Exampur", "exampurapi.classx.co.in", "v3"),
    ("Army Study Live", "armystudyliveclassesapi.classx.co.in", "v3"),
    ("Ashish Singh Lec", "ashishsinghlecturesapi.classx.co.in", "v3"),
    ("Commando Academy", "commandoacademyapi.appx.co.in", "v3"),
    ("Dhananjay IAS", "dhananjayiasacademyapi.classx.co.in", "v3"),
    ("E1 Coaching", "e1coachingcenterapi.classx.co.in", "v3"),
    ("Education Adda", "educationaddaplusapi.classx.co.in", "v3"),
    ("GK Cafe", "gkcafeapi.classx.co.in", "v3"),
    ("Goal Yaan", "goalyaanapi.appx.co.in", "v3"),
    ("Grow Academy", "growacademyapi.classx.co.in", "v3"),
    ("Gyan Bindu", "gyanbinduapi.appx.co.in", "v3"),
    ("MD Classes", "mdclassesapi.classx.co.in", "v3"),
    ("MG Concept", "mgconceptapi.classx.co.in", "v3"),
    ("NEET Kaka JEE", "neetkakajeeapi.classx.co.in", "v3"),
    ("Neo Spark", "neosparkapi.classx.co.in", "v3"),
    ("NG Learners", "nglearnersapi.classx.co.in", "v3"),
    ("Nimisha Bansal", "nimishabansalapi.appx.co.in", "v3"),
    ("Nirman IAS", "nirmaniasapi.classx.co.in", "v3"),
    ("Note Book", "notebookapi.classx.co.in", "v3"),
    ("Ocean Gurukul", "oceangurukulsapi.classx.co.in", "v3"),
    ("Officers Academy", "theofficersacademyapi.classx.co.in", "v3"),
    ("Parmar SSC", "parmaracademyapi.classx.co.in", "v3"),
    ("Perfection Academy", "perfectionacademyapi.appx.co.in", "v3"),
    ("RG Vikramjeet", "rgvikramjeetapi.akamai.net.in", "v3"),
    ("RK Sir Official", "rksirofficialapi.classx.co.in", "v3"),
    ("RWA (Rojgar)", "rozgarapinew.teachx.in", "v3"),
    ("Sachin Academy", "sachinacademyapi.classx.co.in", "v3"),
    ("Sahil Sir", "quicktrickssahilsirapi.classx.co.in", "v2"),
    ("Samyak IAS", "samyakapi.classx.co.in", "v3"),
    ("Sankalp Classes", "sankalpclassesapi.classx.co.in", "v3"),
    ("Science Fun", "sciencefunapi.classx.co.in", "v3"),
    ("Space IAS", "spaceiasapi.classx.co.in", "v3"),
    ("SSC Gurukul", "ssggurukulapi.appx.co.in", "v3"),
    ("SSC Maker", "sscmakerexampreparationapi.classx.co.in", "v3"),
    ("Study Mantra", "studymantraapi.classx.co.in", "v3"),
    ("Target Plus", "targetpluscoachingapi.classx.co.in", "v3"),
    ("Target UPSC", "targetupscapi.classx.co.in", "v3"),
    ("Think SSC", "thinksscapi.classx.co.in", "v3"),
    ("Tutors Adda", "tutorsaddaapi.classx.co.in", "v3"),
    ("UC Live", "ucliveapi.classx.co.in", "v2"),
    ("Vidya Bihar", "vidyabiharapi.teachx.in", "v3"),
    ("VJ Education", "vjeducationapi.appx.co.in", "v3"),
    ("Winners Institute", "winnersinstituteapi.classx.co.in", "v3"),
    ("YesOfficer", "yesofficerapi.classx.co.in", "v3"),
    ("Yodha App", "yodhaappapi.classx.co.in", "v3"),
]

_CURATED_PER_PAGE = 14
_CURATED_TOTAL_PAGES = (len(CURATED_COACHING_APPS) + _CURATED_PER_PAGE - 1) // _CURATED_PER_PAGE


def _build_curated_page_kb(page: int) -> InlineKeyboardMarkup:
    page = max(0, min(page, _CURATED_TOTAL_PAGES - 1))
    start_i = page * _CURATED_PER_PAGE
    end_i = min(start_i + _CURATED_PER_PAGE, len(CURATED_COACHING_APPS))

    rows: list[list[InlineKeyboardButton]] = []
    if page == 0:
        rows.append([
            InlineKeyboardButton("📄 Patched /txt (RWA/Mission)", callback_data="cmd_txt_"),
            InlineKeyboardButton("🎯 ClassPlus Direct", callback_data="cmd_cpd_"),
        ])

    row: list[InlineKeyboardButton] = []
    for idx in range(start_i, end_i):
        label = CURATED_COACHING_APPS[idx][0]
        row.append(InlineKeyboardButton(f"🎓 {label}", callback_data=f"capp_{idx}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)

    prev_page = (page - 1) % _CURATED_TOTAL_PAGES
    next_page = (page + 1) % _CURATED_TOTAL_PAGES
    rows.append([
        InlineKeyboardButton("« Prev", callback_data=f"cpage_{prev_page}"),
        InlineKeyboardButton(f"📄 {page + 1}/{_CURATED_TOTAL_PAGES}", callback_data="ignore"),
        InlineKeyboardButton("Next »", callback_data=f"cpage_{next_page}"),
    ])
    rows.append([
        InlineKeyboardButton("🔥 Popular Apps", callback_data="manual_"),
        InlineKeyboardButton("🏠 Home", callback_data="home_"),
    ])
    return InlineKeyboardMarkup(rows)


CURATED_PAGE_KBS: list[InlineKeyboardMarkup] = [
    _build_curated_page_kb(p) for p in range(_CURATED_TOTAL_PAGES)
]

EXTRACTORS_HUB_KB = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("🔥 Popular Apps", callback_data="manual_"),
        InlineKeyboardButton("📚 49 Coaching Apps (A–Z)", callback_data="cpage_0"),
    ],
    [
        InlineKeyboardButton("🔮 AppX v1–v4 & OTP", callback_data="menu_appx_"),
        InlineKeyboardButton("📓 AppX 1000+ Directory", callback_data="appxlist"),
    ],
    [
        InlineKeyboardButton("🔍 Find AppX API", callback_data="findapi_"),
        InlineKeyboardButton("🧹 Clear Saved Logins", callback_data="cmd_appx_logout_"),
    ],
    [
        InlineKeyboardButton("🔓 Without-Login Mode", callback_data="custom_"),
        InlineKeyboardButton("🏠 Main Menu", callback_data="home_"),
    ],
])

POPULAR_APPS_KB = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("🔮 AppX", callback_data="appxone_"),
        InlineKeyboardButton("📓 AppX List", callback_data="appxlist"),
    ],
    [
        InlineKeyboardButton("🎯 ClassPlus", callback_data="classplus_"),
        InlineKeyboardButton("⚡ Physics Wallah", callback_data="pw_"),
    ],
    [
        InlineKeyboardButton("🚀 Careerwill", callback_data="cw_"),
        InlineKeyboardButton("📘 Adda 247", callback_data="adda_"),
    ],
    [
        InlineKeyboardButton("🧠 Study IQ", callback_data="iq_"),
        InlineKeyboardButton("🏛️ KD Campus", callback_data="kdlive_"),
    ],
    [
        InlineKeyboardButton("🌟 Utkarsh", callback_data="utkarsh_"),
        InlineKeyboardButton("🎓 Khan GS", callback_data="khan_"),
    ],
    [
        InlineKeyboardButton("📝 ExamPur", callback_data="exampur_txt"),
        InlineKeyboardButton("📖 My Pathshala", callback_data="my_pathshala_"),
    ],
    [
        InlineKeyboardButton("🧹 Clear Logins", callback_data="cmd_appx_logout_"),
        InlineKeyboardButton("📚 All Coaching", callback_data="cpage_0"),
    ],
    [
        InlineKeyboardButton("⬅️ Back", callback_data="menu_downloader_hub_"),
        InlineKeyboardButton("🏠 Home", callback_data="home_"),
    ],
])

COACHING_APPS_KB = CURATED_PAGE_KBS[0]

APPX_VERSIONS_KB = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("🚀 AppX v4 (Latest)", callback_data="appx_"),
        InlineKeyboardButton("⚡ AppX v3", callback_data="v3_"),
    ],
    [
        InlineKeyboardButton("📦 AppX v2", callback_data="v2_"),
        InlineKeyboardButton("🧩 AppX v1", callback_data="v1_"),
    ],
    [
        InlineKeyboardButton("📲 AppX OTP Login", callback_data="appxotp_"),
        InlineKeyboardButton("📓 AppX A–Z List", callback_data="appxlist"),
    ],
    [
        InlineKeyboardButton("⬅️ Back", callback_data="manual_"),
        InlineKeyboardButton("🏠 Home", callback_data="home_"),
    ],
])

WITHOUT_LOGIN_KB = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("⚡ Physics Wallah", callback_data="pwwp"),
        InlineKeyboardButton("🔮 AppX", callback_data="appxwp"),
    ],
    [
        InlineKeyboardButton("🎯 ClassPlus", callback_data="cpwp"),
        InlineKeyboardButton("🔍 Find AppX API", callback_data="findapi_"),
    ],
    [
        InlineKeyboardButton("⬅️ Back", callback_data="menu_downloader_hub_"),
        InlineKeyboardButton("🏠 Home", callback_data="home_"),
    ],
])

UPLOADER_MENU_KB = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("📤 Upload .TXT / URL", callback_data="cmd_upload_"),
        InlineKeyboardButton("⚙️ Settings", callback_data="setttings"),
    ],
    [
        InlineKeyboardButton("🧰 Converters", callback_data="menu_converters_"),
        InlineKeyboardButton("📨 Tools", callback_data="menu_tools_"),
    ],
    [
        InlineKeyboardButton("🛑 Stop", callback_data="cmd_stop_"),
        InlineKeyboardButton("🧹 Clean", callback_data="cmd_clean_"),
    ],
    [InlineKeyboardButton("🏠 Main Menu", callback_data="home_")],
])

CONVERTERS_MENU_KB = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("🌐 TXT → HTML Player", callback_data="cmd_t2h_"),
        InlineKeyboardButton("📝 Text → TXT File", callback_data="cmd_t2t_"),
    ],
    [
        InlineKeyboardButton("📺 YouTube → TXT", callback_data="cmd_y2t_"),
        InlineKeyboardButton("🎵 YouTube → MP3", callback_data="cmd_ytm_"),
    ],
    [
        InlineKeyboardButton("🍪 Set YT Cookies", callback_data="cmd_cookies_"),
        InlineKeyboardButton("📥 Get YT Cookies", callback_data="cmd_getcookies_"),
    ],
    [
        InlineKeyboardButton("⬅️ Back", callback_data="menu_uploader_"),
        InlineKeyboardButton("🏠 Home", callback_data="home_"),
    ],
])

TOOLS_MENU_KB = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("📨 Forwarder", callback_data="cmd_forward_"),
        InlineKeyboardButton("✏️ Sort / Clean TXT", callback_data="cmd_e2t_"),
    ],
    [
        InlineKeyboardButton("🪪 My ID", callback_data="cmd_id_"),
        InlineKeyboardButton("💳 My Plan", callback_data="cmd_plan_"),
    ],
    [
        InlineKeyboardButton("📊 System Status", callback_data="menu_status_"),
        InlineKeyboardButton("📖 A–Z Commands", callback_data="menu_az_"),
    ],
    [InlineKeyboardButton("🏠 Main Menu", callback_data="home_")],
])

ADMIN_MENU_KB = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("📊 Bot Stats", callback_data="cmd_stats_"),
        InlineKeyboardButton("⚡ System Status", callback_data="menu_status_"),
    ],
    [
        InlineKeyboardButton("👥 Users & Plans", callback_data="menu_usermgmt_"),
        InlineKeyboardButton("📢 Broadcast", callback_data="menu_broadcast_"),
    ],
    [
        InlineKeyboardButton("📜 Download Logs", callback_data="cmd_logs_"),
        InlineKeyboardButton("🧹 Clean Temp", callback_data="cmd_clean_"),
    ],
    [InlineKeyboardButton("🔄 Restart Bot", callback_data="cmd_restart_")],
    [InlineKeyboardButton("🏠 Main Menu", callback_data="home_")],
])

HOME_ONLY_KB = InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Main Menu", callback_data="home_")]])
ADMIN_BACK_KB = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("⬅️ Admin Panel", callback_data="menu_admin_"),
        InlineKeyboardButton("🏠 Home", callback_data="home_"),
    ]
])


def _build_alphabet_kb() -> InlineKeyboardMarkup:
    rows = []
    row = []
    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        row.append(InlineKeyboardButton(ch, callback_data=f"alpha_{ch}"))
        # Five letters per row keeps alphabet buttons comfortably tappable on mobile.
        if len(row) == 5:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([
        InlineKeyboardButton("⬅️ Hub", callback_data="modes_"),
        InlineKeyboardButton("🏠 Home", callback_data="home_"),
    ])
    return InlineKeyboardMarkup(rows)


ALPHABET_KB = _build_alphabet_kb()

# Backward-compatible aliases
buttons = MAIN_MENU_KB
modes_button = EXTRACTORS_HUB_KB.inline_keyboard


def _build_appx_page_kb(letter: str, page: int = 0) -> tuple[InlineKeyboardMarkup, int, int]:
    entries = _APPX_BY_LETTER.get(letter, [])
    per_page = 20
    total_pages = max(1, (len(entries) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = entries[page * per_page : (page + 1) * per_page]

    rows = []
    row = []
    for idx, item in chunk:
        raw_name = str(item.get("name", "App"))
        pretty = raw_name.replace("api", "").replace("Api", "").strip()
        pretty = " ".join(w.capitalize() for w in pretty.split()) or raw_name
        row.append(InlineKeyboardButton(f"💠 {pretty[:22]}", callback_data=f"appidx_{idx}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("« Prev", callback_data=f"page_{letter}_{page - 1}"))
    nav.append(InlineKeyboardButton("🔤 A–Z", callback_data="appxlist"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton("Next »", callback_data=f"page_{letter}_{page + 1}"))
    rows.append(nav)
    rows.append([InlineKeyboardButton("🏠 Main Menu", callback_data="home_")])
    return InlineKeyboardMarkup(rows), total_pages, len(entries)


async def _safe_answer(query, text: str = "", show_alert: bool = False) -> None:
    """Acknowledge callback query safely (ignores expired QUERY_ID_INVALID after mobile reconnects)."""
    try:
        await query.answer(text, show_alert=show_alert)
    except Exception:
        pass


async def _smart_edit(query: CallbackQuery, text: str, reply_markup=None) -> None:
    """Fast, safe message edit supporting both text and photo messages."""
    try:
        if getattr(query.message, "photo", None):
            await query.message.edit_caption(text, reply_markup=reply_markup)
        else:
            await query.message.edit_text(text, reply_markup=reply_markup, disable_web_page_preview=True)
    except Exception as exc:
        if "MESSAGE_NOT_MODIFIED" in str(exc):
            return
        await query.message.reply_text(text, reply_markup=reply_markup, disable_web_page_preview=True)


# ── /start Command (Instant Text Dashboard) ───────────────────────────────────
@app.on_message(filters.command(["start"]))
async def start_command(client: Client, message):
    if config.FORCE_CHANNEL:
        blocked = await subscribe(client, message)
        if blocked == 1:
            return

    uid = message.from_user.id if message.from_user else 0
    role = "Admin 👑" if _is_admin(uid) else "Member ✨"
    mention = message.from_user.mention if message.from_user else "User"
    text = _start_text(mention, role)

    # Instant rich text response by default (avoids slow external image fetches)
    if config.BOT_PHOTO_URL:
        try:
            await message.reply_photo(photo=config.BOT_PHOTO_URL, caption=text, reply_markup=_main_kb(uid))
            return
        except Exception:
            pass
    await message.reply_text(text, reply_markup=_main_kb(uid), disable_web_page_preview=True)


# ── Fast Dedicated AppX A–Z & Without-Login Handlers ──────────────────────────
@app.on_callback_query(filters.regex("^appxlist$"))
async def cb_appxlist(_: Client, query: CallbackQuery):
    await _safe_answer(query)
    _load_appx_cache()
    total = len(_APPX_LIST)
    await _smart_edit(
        query,
        f"📓 **APPX A–Z DIRECTORY** (`{total}` Institutes)\n"
        "━━━━━━━━━━━━━━━━━━━━━━━\n"
        "Tap any letter to browse:",
        reply_markup=ALPHABET_KB,
    )


@app.on_callback_query(filters.regex(r"^alpha_[A-Z]$"))
async def cb_alpha(_: Client, query: CallbackQuery):
    letter = query.data.split("_", 1)[1]
    kb, total_pages, count = _build_appx_page_kb(letter, 0)
    if count == 0:
        await _safe_answer(query, f"No apps found starting with {letter}", show_alert=True)
        return
    await _safe_answer(query)
    await _smart_edit(
        query,
        f"📓 **AppX Apps — Letter `{letter}`** (`{count}` apps | Page 1/{total_pages})",
        reply_markup=kb,
    )


@app.on_callback_query(filters.regex(r"^page_[A-Z]_\d+$"))
async def cb_alpha_page(_: Client, query: CallbackQuery):
    _, letter, page_s = query.data.split("_", 2)
    page = int(page_s)
    await _safe_answer(query)
    kb, total_pages, count = _build_appx_page_kb(letter, page)
    await _smart_edit(
        query,
        f"📓 **AppX Apps — Letter `{letter}`** (`{count}` apps | Page {page + 1}/{total_pages})",
        reply_markup=kb,
    )


@app.on_callback_query(filters.regex(r"^appidx_\d+$"))
async def cb_appx_item(client: Client, query: CallbackQuery):
    idx = int(query.data.split("_", 1)[1])
    if idx < 0 or idx >= len(_APPX_LIST):
        await _safe_answer(query, "App entry expired. Please reopen list.", show_alert=True)
        return
    item = _APPX_LIST[idx]
    name = item.get("name", "AppX")
    api = str(item.get("api", "")).replace("https://", "").replace("http://", "").strip("/")
    await _safe_answer(query, f"Launching {name}...")
    try:
        from Extractor.modules.appex_v3 import appex_v3_txt
        await appex_v3_txt(client, query.message, api, name)
    except Exception as exc:
        LOGGER.exception("Error in cb_appx_item (%s): %s", name, exc)
        await query.message.reply_text(f"❌ **Error launching {name}:** `{exc}`")


@app.on_callback_query(filters.regex(r"^(pwwp|appxwp|cpwp)$"))
async def cb_without_login(client: Client, query: CallbackQuery):
    user_id = query.from_user.id
    if not _is_admin(user_id):
        denied = await chk_user(query, user_id)
        if denied == 1:
            return
    else:
        await _safe_answer(query, "Launching Without-Login extractor...")

    chat_id = query.message.chat.id
    _interactive_set = None
    try:
        from Extractor.modules.uploader_hub import _active_interactive_chats as _interactive_set
        _interactive_set.add(chat_id)
    except Exception:
        _interactive_set = None

    try:
        if query.data == "pwwp":
            from Extractor.modules.freepw import process_pwwp
            await process_pwwp(client, query.message, user_id)
        elif query.data == "appxwp":
            from Extractor.modules.freeappx import process_appxwp
            await process_appxwp(client, query.message, user_id)
        elif query.data == "cpwp":
            from Extractor.modules.freecp import process_cpwp
            await process_cpwp(client, query.message, user_id)
    except Exception as exc:
        LOGGER.exception("Error in cb_without_login (%s): %s", query.data, exc)
        await query.message.reply_text(f"❌ **Error in `{query.data}`:** `{exc}`")
    finally:
        if _interactive_set is not None:
            _interactive_set.discard(chat_id)


@app.on_callback_query(filters.regex(r"^cpage_\d+$"))
async def cb_curated_page(_: Client, query: CallbackQuery):
    page = int(query.data.split("_", 1)[1]) % _CURATED_TOTAL_PAGES
    await _safe_answer(query)
    await _smart_edit(
        query,
        script.COACHING_APPS_TXT.format(page + 1, _CURATED_TOTAL_PAGES),
        reply_markup=CURATED_PAGE_KBS[page],
    )


@app.on_callback_query(filters.regex(r"^capp_\d+$"))
async def cb_curated_app(client: Client, query: CallbackQuery):
    idx = int(query.data.split("_", 1)[1])
    if idx < 0 or idx >= len(CURATED_COACHING_APPS):
        await _safe_answer(query, "App not found.", show_alert=True)
        return
    name, api, version = CURATED_COACHING_APPS[idx]
    await _safe_answer(query, f"Launching {name}...")
    try:
        if version == "v2":
            from Extractor.modules.appex_v2 import appex_v2_txt
            await appex_v2_txt(client, query.message, api, name)
        else:
            from Extractor.modules.appex_v3 import appex_v3_txt
            await appex_v3_txt(client, query.message, api, name)
    except Exception as exc:
        LOGGER.exception("Error in cb_curated_app (%s): %s", name, exc)
        await query.message.reply_text(f"❌ **Error launching {name}:** `{exc}`")


@app.on_callback_query(filters.regex("^ignore$"))
async def cb_ignore(_: Client, query: CallbackQuery):
    await _safe_answer(query)


# ── Unified Fast Callback Router (Excludes Origin & Uploader Settings) ────────
_EXTERNAL_CB_PATTERN = (
    r"^(og_|setttings$|quality_|caption_style_command$|file_name_command$|"
    r"viideo_thumbnail_command$|pddf_thumbnail_command$|add_credit_command$|"
    r"cp_token_command$|pw_token_command$|cw_token_command$|"
    r"video_watermark_command$|pdf_watermark_command$|topic_command$|"
    r"resset_command$|thummbnail_command$|wattermark_command$|set_token_command$|"
    r"appxlist$|alpha_|page_|appidx_|cpage_|capp_|pwwp$|appxwp$|cpwp$|ignore$)"
)

# Static menu navigation map (O(1) instant edit)
_MENU_ROUTES = {
    "menu_downloader_hub_": (script.DOWNLOADER_HUB_TXT, DOWNLOADER_HUB_KB),
    "modes_": (script.EXTRACTORS_HUB_TXT, EXTRACTORS_HUB_KB),
    "manual_": (script.POPULAR_APPS_TXT, POPULAR_APPS_KB),
    "more_apps_": (script.COACHING_APPS_TXT.format(1, _CURATED_TOTAL_PAGES), CURATED_PAGE_KBS[0]),
    "menu_appx_": (script.APPX_VERSION_TXT, APPX_VERSIONS_KB),
    "custom_": (script.WITHOUT_LOGIN_TXT, WITHOUT_LOGIN_KB),
    "menu_uploader_": (script.UPLOADER_MENU_TXT, UPLOADER_MENU_KB),
    "menu_converters_": (script.CONVERTERS_MENU_TXT, CONVERTERS_MENU_KB),
    "menu_tools_": (script.TOOLS_MENU_TXT, TOOLS_MENU_KB),
    "menu_az_": (script.HELP_TXT, HOME_ONLY_KB),
}


async def _appx_one_flow(client: Client, msg):
    """Unified AppX entry: accept website URL / API host / app name,
    auto-resolve to the correct API host, then run the v3 engine (which
    handles ID+Password / OTP / Token login, both course endpoints,
    session cache and 429 backoff)."""
    from Extractor.core.appx_resolver import resolve_appx
    ask = await client.ask(
        msg.chat.id,
        text=(
            "🔮 **APPX EXTRACTOR**\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Send **anything** — I'll figure it out:\n\n"
            "• 🌐 Website — `https://12minutestoclat.com/`\n"
            "• 🔗 API host — `yesofficerapi.classx.co.in`\n"
            "• 🔤 App name — `12 minutes to clat`\n\n"
            "⏳ 60s · /cancel to stop"
        ),
    )
    raw = (ask.text or "").strip() if ask else ""
    status, api, name, cands = resolve_appx(raw)
    if status == "ok":
        await msg.reply_text(f"✅ **App found:** {name}")
        from Extractor.modules.appex_v3 import appex_v3_txt
        await appex_v3_txt(client, msg, api, name)
    elif status == "many":
        rows, row = [], []
        for idx, nm, _ap in cands:
            row.append(InlineKeyboardButton(f"👑 {nm}", callback_data=f"appidx_{idx}"))
            if len(row) == 2:
                rows.append(row)
                row = []
        if row:
            rows.append(row)
        rows.append([InlineKeyboardButton("📓 Full A–Z List", callback_data="appxlist")])
        await msg.reply_text(
            f"🔎 **{len(cands)} apps match** — which one?",
            reply_markup=InlineKeyboardMarkup(rows),
        )
    else:
        await msg.reply_text(
            "❌ **AppX app not found.**\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Send one of these:\n"
            "• App website — `https://yoursite.com/`\n"
            "• Or API host — `nameapi.classx.co.in`\n"
            "• Or the app name\n\n"
            "Or pick an app from the 📓 list.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("📓 AppX A–Z List", callback_data="appxlist")]]
            ),
        )


@app.on_callback_query(~filters.regex(_EXTERNAL_CB_PATTERN))
async def handle_callback(client: Client, query: CallbackQuery):
    try:
        await _dispatch_callback(client, query)
    except Exception as exc:
        LOGGER.exception("Unhandled error in callback '%s': %s", getattr(query, "data", ""), exc)
        if getattr(query, "message", None):
            try:
                await query.message.reply_text(f"❌ **Action failed (`{query.data}`):** `{exc}`")
            except Exception:
                pass


async def _dispatch_callback(client: Client, query: CallbackQuery):
    data = query.data or ""
    msg = query.message
    uid = query.from_user.id if query.from_user else 0

    # 1. Home dashboard
    if data == "home_":
        await _safe_answer(query)
        role = "Admin 👑" if _is_admin(uid) else "Member ✨"
        await _smart_edit(query, _start_text(query.from_user.mention, role), reply_markup=_main_kb(uid))
        return

    # 2. Instant O(1) static sub-menus
    if data in _MENU_ROUTES:
        await _safe_answer(query)
        text, kb = _MENU_ROUTES[data]
        await _smart_edit(query, text, reply_markup=kb)
        return

    # 3. Admin-gated panels
    if data == "menu_admin_":
        if not _is_admin(uid):
            await _safe_answer(query, "🔒 Admin / Owner only panel!", show_alert=True)
            return
        await _safe_answer(query)
        await _smart_edit(query, script.ADMIN_MENU_TXT, reply_markup=ADMIN_MENU_KB)
        return

    if data == "menu_broadcast_":
        if not _is_admin(uid):
            await _safe_answer(query, "🔒 Admin only!", show_alert=True)
            return
        await _safe_answer(query)
        await _smart_edit(query, script.BROADCAST_GUIDE_TXT, reply_markup=ADMIN_BACK_KB)
        return

    if data == "menu_usermgmt_":
        if not _is_admin(uid):
            await _safe_answer(query, "🔒 Admin only!", show_alert=True)
            return
        await _safe_answer(query)
        await _smart_edit(query, script.USER_MGMT_GUIDE_TXT, reply_markup=ADMIN_BACK_KB)
        return

    # Always acknowledge click immediately for instant UI responsiveness
    await _safe_answer(query)

    # 4. Popular App Extractors (Page 1)
    if data in ("appxone_", "appx_", "appxotp_"):
        await _appx_one_flow(client, msg)
    elif data == "v1_":
        from Extractor.modules.appex_v1 import api_v1
        user = await client.get_users(uid)
        await api_v1(client, msg, user)
    elif data in ("v2_", "v3_", "v4_"):
        from Extractor.core.appx_resolver import resolve_appx
        api_msg = await client.ask(msg.chat.id, text="**SEND APPX API / WEBSITE / NAME**\nExample: `tcsexamzoneapi.classx.co.in`")
        raw = (api_msg.text or "").strip()
        st, rapi, rname, _ = resolve_appx(raw)
        api_txt = rapi if st == "ok" else raw
        name = rname if st == "ok" else (api_txt.split(".")[0].replace("api", "") or "AppX")
        if data == "v3_":
            from Extractor.modules.appex_v3 import appex_v3_txt
            await appex_v3_txt(client, msg, api_txt, name)
        else:
            from Extractor.modules.appex_v2 import appex_v2_txt
            await appex_v2_txt(client, msg, api_txt, name)
    elif data == "classplus_":
        from Extractor.modules.classplus import classplus_txt
        await classplus_txt(client, msg)
    elif data == "pw_":
        from Extractor.modules.pw import pw_login
        await pw_login(client, msg)
    elif data in ("cw_", "cw"):
        from Extractor.modules.careerwill import career_will
        await career_will(client, msg)
    elif data == "adda_":
        from Extractor.modules.adda import adda_command_handler
        await adda_command_handler(client, msg)
    elif data == "iq_":
        from Extractor.modules.iq import handle_iq_logic
        await handle_iq_logic(client, msg)
    elif data == "kdlive_":
        from Extractor.modules.kdlive import kdlive
        await kdlive(client, msg)
    elif data == "utkarsh_":
        from Extractor.modules.utk import handle_utk_logic
        await handle_utk_logic(client, msg)
    elif data == "khan_":
        from Extractor.modules.khan import khan_login
        await khan_login(client, msg)
    elif data == "exampur_txt":
        from Extractor.modules.exampur import exampur_txt
        await exampur_txt(client, msg)
    elif data == "my_pathshala_":
        from Extractor.modules.mypathshala import my_pathshala_login
        await my_pathshala_login(client, msg)
    elif data == "findapi_":
        from Extractor.modules.findapi import findapis_extract
        await findapis_extract(client, msg)

    # 5. Coaching Extractors (Page 2)
    elif data == "cmd_txt_":
        from Extractor.modules.txt import account_login
        await account_login(client, msg)
    elif data == "cmd_rgv_":
        from Extractor.modules.rg_vikramjeet import rgvikram_txt
        await rgvikram_txt(client, msg, "rgvikramjeetapi.classx.co.in", "RG Vikramjeet")
    elif data == "cmd_cpd_":
        from Extractor.modules.cpd import account_login
        await account_login(client, msg)
    elif data == "cmd_e1_":
        from Extractor.modules.e1 import account_login
        await account_login(client, msg)
    elif data == "cmd_vidya_":
        from Extractor.modules.vidya import account_login
        await account_login(client, msg)
    elif data == "cmd_ocean_":
        from Extractor.modules.ocean import account_login
        await account_login(client, msg)
    elif data == "cmd_winners_":
        from Extractor.modules.winners import account_login
        await account_login(client, msg)
    elif data == "cmd_mgconcept_":
        from Extractor.modules.mgconcept import account_login
        await account_login(client, msg)
    elif data == "cmd_samyak_":
        from Extractor.modules.sam import account
        await account(client, msg)

    # 6. Uploader, Converters & Forwarder Direct Launchers
    elif data == "cmd_upload_":
        from Extractor.modules.uploader_hub import upload_prompt_cmd
        await upload_prompt_cmd(client, msg)
    elif data == "cmd_t2h_":
        from Extractor.modules.uploader_hub import call_html_handler
        await call_html_handler(client, msg)
    elif data == "cmd_t2t_":
        from Extractor.modules.uploader_hub import call_text_to_txt
        await call_text_to_txt(client, msg)
    elif data == "cmd_y2t_":
        from Extractor.modules.uploader_hub import call_y2t_handler
        await call_y2t_handler(client, msg)
    elif data == "cmd_ytm_":
        from Extractor.modules.uploader_hub import call_ytm_handler
        await call_ytm_handler(client, msg)
    elif data == "cmd_cookies_":
        from Extractor.modules.uploader_hub import call_cookies_handler
        await call_cookies_handler(client, msg)
    elif data == "cmd_getcookies_":
        from Extractor.modules.uploader_hub import call_getcookies_handler
        await call_getcookies_handler(client, msg)
    elif data == "cmd_forward_":
        from Extractor.modules.forward import forward_range_handler
        await forward_range_handler(client, msg)
    elif data == "cmd_e2t_":
        from Extractor.modules.edit_txt import e2t_flow
        await e2t_flow(client, msg)
    elif data == "cmd_stop_":
        from Extractor.modules.uploader_hub import stop_upload_cmd
        await stop_upload_cmd(client, msg)
    elif data == "cmd_clean_":
        from Extractor.modules.uploader_hub import clean_command
        await clean_command(client, msg)
    elif data == "menu_status_":
        from Extractor.modules.uploader_hub import status_command
        await status_command(client, msg)
    elif data == "cmd_id_":
        role = "Admin 👑" if _is_admin(uid) else "Member ✨"
        await msg.reply_text(
            f"🪪 **Your Account Info**\n━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• **Name:** {query.from_user.first_name}\n"
            f"• **Username:** @{query.from_user.username or 'N/A'}\n"
            f"• **User ID:** `{uid}`\n"
            f"• **Chat ID:** `{msg.chat.id}`\n"
            f"• **Role:** {role}"
        )
    elif data == "cmd_plan_":
        if _is_admin(uid):
            await msg.reply_text("👑 **You are a Bot Admin/Owner** — unlimited access to all modules!")
        else:
            from Extractor.core.mongo import plans_db
            prem = await plans_db.check_premium(uid)
            if prem:
                await msg.reply_text(f"💎 **Premium Active!** Expires: `{prem.get('expire_date', 'N/A')}`")
            else:
                await msg.reply_text("ℹ️ **Free Member** — Contact the bot owner to unlock premium features.")
    elif data == "cmd_stats_":
        if not _is_admin(uid):
            return
        from Extractor.core.mongo import plans_db, usersdb
        users = await usersdb.get_users()
        prems = await plans_db.premium_users()
        await msg.reply_text(
            f"📊 **Bot Statistics**\n━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• **Registered Users:** `{len(users)}`\n"
            f"• **Premium Users:** `{len(prems)}`\n"
            f"• **AppX Institutes Indexed:** `{len(_APPX_LIST)}`"
        )
    elif data == "cmd_logs_":
        from Extractor.modules.uploader_hub import send_logs_cmd
        await send_logs_cmd(client, msg)
    elif data == "cmd_restart_":
        if not _is_admin(uid):
            return
        from Extractor.modules.utils_cmd import restart_handler
        await restart_handler(client, msg)
    elif data == "cmd_appx_logout_":
        from Extractor.modules.appex_v3 import appx_logout_cmd
        await appx_logout_cmd(client, msg)
    elif data == "close_data":
        try:
            await msg.delete()
        except Exception:
            pass
