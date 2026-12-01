# AllInOne-TxtExtractor

Unified, Python 3.14 & Termux-ready **All-in-One Telegram Course TXT Extractor, DRM Uploader, Converters & Channel Forwarder Bot** — cleanly merged from **4 repositories** with a modern categorized A-to-Z dashboard UI:

1. **`LUCIFER-TXT-EXTRACTER--UPLODER-main`** — AppX v1–v4, `appxapis.json` A–Z directory, Classplus, PW, Careerwill, Adda247, StudyIQ, KD Live, Khan GS, Exampur, Utkarsh, MyPathshala, RG Vikramjeet, without-login extractors, plans, broadcast, stats.
2. **`txtExtractor-master`** (with Gemini merged patches) — Patched `/txt` (safe `ID*Password` validation, fixed topic URL, AES-128-CBC decrypt + `bot_bridge` summary), patched `/forward` (`safe_forward_range` + `msg2` channel validation), `/e1`, `/vidya`, `/ocean`, `/winners`, `/mgconcept`, `/samyak`, `/cpd`, `/restart`, `/log`.
3. **`TXT-EXTRACTOR-main`** — Clean `Extractor/` package structure, `img/` assets, Flask keep-alive.
4. **`Ownermood/uploder-txt`** — Full **TXT-to-Video/PDF DRM Uploader** (`uploader/drm_handler.py`, `saini.py`, `appx_al.py`, `cp_encn.py`, `custom_cipher.py`, `cw_helper.py`, `topic_handler.py`, `vidwater.ttf`), **Origin / Graphy Extractor** (`/origin`, `/ologin`, `/odebug`), **TXT-to-HTML Player** (`/t2h`), **Text-to-TXT** (`/t2t`), **YouTube Suite** (`/y2t`, `/ytm`, `/cookies`, `/getcookies`), interactive **Uploader Settings UI** (`/settings`), auto temp cleanup, `/status`, `/clean`, `/stop`, and `LocalFallbackDatabase` with Termux DNS fix.

## Modern A–Z Dashboard (`/start`)
- **📥 TXT Extractors (25+ Apps)** — Page 1 (Popular Apps), Page 2 (Patched Coaching Apps), Without-Login Mode
- **🎬 TXT Uploader & DRM** — Send any `.txt` file or URL directly in private chat to auto-download & upload
- **🔐 Origin / Graphy** — Interactive Graphy / Origin extractor login & downloader
- **🧰 HTML / YT / TXT Converters** — `/t2h`, `/t2t`, `/y2t`, `/ytm`, `/cookies`
- **📨 Forwarder & Tools** — `/forward`, `/broadcast`, `/bforward`, `/id`, `/status`
- **⚙️ Uploader Settings** — Live UI for Quality (`144p`–`1080p`), Caption Style, Suffix, Thumbnail, Watermark, Auto-Topic, Platform Tokens & Reset
- **📖 All Commands (A–Z)** — Complete alphabetical reference via button or `/help`

## Quick Start (Termux / Python 3.14)

```bash
git clone https://github.com/Ownermood/AllInOne-TxtExtractor.git
cd AllInOne-TxtExtractor
cp .env.example .env
# Edit .env with API_ID, API_HASH, BOT_TOKEN, OWNER_ID
pip install -r requirements-termux.txt
python main.py
```

## Quick Start (Linux / VPS / Docker)

```bash
cp .env.example .env
pip install -r requirements.txt
python3 main.py
# or: python3 -m Extractor
```

## Testing

```bash
python3 -m compileall -q .
python3 -m unittest discover -s tests -v
```
