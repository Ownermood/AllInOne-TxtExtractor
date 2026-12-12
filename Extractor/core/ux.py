"""Shared UI text helpers for a consistent look across every extractor flow.

One divider, one header format, one status-emoji set. This module holds TEXT
and LAYOUT helpers only — no logic, no network, no imports from the bot. Every
extractor builds its "please wait / done / failed" lines and file captions with
these so the whole bot reads the same way.

The divider matches uploader/ui.py's LINE so the uploader and the extractors
share a single divider character and width.
"""

# The one divider used everywhere (same width as uploader/ui.py LINE).
LINE = "━━━━━━━━━━━━━━━━━━"

# The one brand shown on every extracted file/summary, written exactly as the
# owner wants it (Unicode-bold) and linked like the existing uploader credit.
# Owner can override the text via CREDIT and the link via CREDIT_LINK.
BRAND = "𝐂𝐋𝐀𝐓 𝐎𝐖𝐍𝐄𝐑"
BRAND_LINK = "https://t.me/CLAT_OWNER"


def credit(name: str = "") -> str:
    """Plain-text brand for 'Extracted by' lines (filenames/logs or no-link).

    Always the CLAT OWNER brand, unless an explicit per-extraction `name`
    override is passed (e.g. a user's own credit). The CREDIT env is
    intentionally ignored so the brand stays CLAT OWNER on every deployment.
    """
    if name and name.strip():
        return name.strip()
    return BRAND


def credit_link(name: str = "", link: str = "") -> str:
    """Clickable inline brand (HTML anchor; Pyrogram's default parse mode
    renders HTML). Always CLAT OWNER → BRAND_LINK, unless an explicit `name`
    / `link` override is passed. CREDIT_LINK env is ignored on purpose."""
    import html as _h
    by = name.strip() if (name and name.strip()) else BRAND
    url = (link or "").strip() or BRAND_LINK
    return f'<a href="{_h.escape(url, quote=True)}">{_h.escape(by)}</a>'


def card(title: str, body: str = "") -> str:
    """A titled card: `<TITLE>` then the divider, then an optional body.

    `title` should already carry its leading emoji, e.g. "⚡ PHYSICS WALLAH LOGIN".
    """
    head = (title or "").strip()
    body = (body or "").strip()
    if body:
        return f"{head}\n{LINE}\n{body}"
    return f"{head}\n{LINE}"


import re as _re

_ILLEGAL = _re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def fname(app_name: str, label: str = "", suffix: str = "txt") -> str:
    """Human-readable output filename: '<App> - <Label>.<suffix>'.

    No account/chat ids and no raw slugs — the name is what a person reads.
    Illegal filename characters are stripped, whitespace collapsed, and each
    part length-capped so Telegram and every OS accept it. Every extractor
    builds its output names with this so files read the same everywhere.
    """
    def _clean(s: str, cap: int) -> str:
        s = _ILLEGAL.sub(" ", str(s or ""))
        s = _re.sub(r"\s+", " ", s).strip(" .-_")
        return s[:cap].strip(" .-_")
    app = _clean(app_name, 60) or "Extract"
    lbl = _clean(label, 90)
    base = f"{app} - {lbl}" if lbl else app
    suffix = (suffix or "txt").lstrip(".")
    return f"{base}.{suffix}"


# Consistent status-line prefixes.
def working(msg: str) -> str:
    return f"⏳ {msg}"


def ok(msg: str) -> str:
    return f"✅ {msg}"


def fail(msg: str) -> str:
    return f"❌ {msg}"


def info(msg: str) -> str:
    return f"👉 {msg}"
