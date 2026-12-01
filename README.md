# AllInOne-TxtExtractor

Unified, Python 3.14 & Termux-ready Telegram Course TXT Extractor and Channel Forwarder bot — cleanly merged from:
- **`txtExtractor-master`** (`/txt`, `/forward`, `/e1`, `/vidya`, `/ocean`, `/winners`, `/mgconcept`, `/samyak`, `/cpd`, `/restart`, `/log`, `helper.py`, `p_bar.py`)
- **`TXT-EXTRACTOR-main`** (proper `Extractor/` package structure, `img/`, `app.py`, `utils.py`)
- **`LUCIFER-TXT-EXTRACTER--UPLODER-main`** (`/start` menu, AppX v1–v4, `appxapis.json`, Classplus, PW, Careerwill, Adda247, StudyIQ, KD Live, Khan GS, Exampur, Utkarsh, MyPathshala, RG Vikramjeet, without-login extractors, plans, broadcast, stats)

## Key Fixes Included
- **Python 3.14 Event Loop Fix**: Injects `~/scripts` into `sys.path`, loads `bot_loop_fix` when present, and includes a built-in `ensure_event_loop()` fallback + `asyncio.get_running_loop()` inside async modules.
- **Optional `tgcrypto`**: No `ModuleNotFoundError` on Termux / Android / Python 3.14 when `tgcrypto` is not installed.
- **Pyrogram v2 / Pyrofork Compatibility**: Removed all deprecated `~filters.edited` filters and dead `python-telegram-bot` imports.
- **Patched `/txt` Extractor** (`Extractor/modules/txt.py`):
  - Safe `ID*Password` credential validation (`parse_login_credentials`)
  - Institute host validation guard
  - Fixed topic fetch URL (`fetch_topics_response`)
  - Safe AES-128-CBC decryption + `.txt` generation + `bot_bridge` summary (`write_decrypted_txt_and_summarize`, with built-in fallback if `~/scripts/bot_bridge.py` is absent)
- **Patched `/forward` Range Forwarder** (`Extractor/modules/forward.py`):
  - Validates forwarded target, start, and end messages (same source channel check + reversed range normalization + `FloodWait` retry)
  - Renamed broadcast forward to `/bforward` to avoid command conflicts
- **Fixed StudyIQ (`iq.py`) & `server.py`**: Replaced empty 0-byte `server.py` with a working JSON GET helper and fixed shadowed `datetime` import.
- **Optional MongoDB Fallback**: Works out-of-the-box on Termux even with `MONGO_URL` left empty (uses in-memory storage when unset).

## Quick Start (Termux / Python 3.14)

```bash
git clone <repo-url>
cd AllInOne-TxtExtractor
cp .env.example .env
# Edit .env with your API_ID, API_HASH, BOT_TOKEN, OWNER_ID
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

## Main Commands
- `/start` — Interactive extractor menu (Login & Without-Login modes)
- `/help` — Full list of all commands
- `/txt` — Patched Ankit With Rojgar / Last Exam / Mission Institute extractor
- `/forward` — Safe channel-to-channel message range forwarder
- `/appx`, `/appxm`, `/apiv1`, `/appxotp`, `/getapi` — AppX v1–v4 & API Finder
- `/cp`, `/cpd`, `/pw`, `/cw`, `/adda`, `/iq`, `/kd`, `/khan`, `/exampur`, `/utk`, `/my`, `/rgvikramjeet`
- `/e1`, `/vidya`, `/ocean`, `/winners`, `/mgconcept`, `/samyak`
- `/broadcast`, `/bforward`, `/announce`, `/stats`, `/log`, `/restart`, `/eval`, `/sh`
