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

    Precedence: an explicit `name` → an owner-set CREDIT env (not the default
    bot text) → BRAND. config holds only env constants, so a lazy, guarded
    import keeps this module free of bot logic while still honouring CREDIT.
    """
    if name and name.strip():
        return name.strip()
    try:
        import config as _c
        _v = (getattr(_c, "CREDIT", "") or "").strip()
        _default = (getattr(_c, "BOT_TEXT", "") or "").strip()
        if _v and _v != _default:
            return _v
    except Exception:
        pass
    return BRAND


def credit_link(name: str = "", link: str = "") -> str:
    """Clickable inline brand, same style as the uploader credit link.

    Renders as an HTML anchor (Pyrogram's default parse mode handles HTML).
    Text precedence follows credit(); the URL uses an explicit `link`, else an
    owner-set CREDIT_LINK, else BRAND_LINK.
    """
    import html as _h
    by = credit(name)
    url = (link or "").strip()
    if not url:
        try:
            import config as _c
            _cl = (getattr(_c, "CREDIT_LINK", "") or "").strip()
            if _cl:
                url = _cl
        except Exception:
            pass
    if not url:
        url = BRAND_LINK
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


# Consistent status-line prefixes.
def working(msg: str) -> str:
    return f"⏳ {msg}"


def ok(msg: str) -> str:
    return f"✅ {msg}"


def fail(msg: str) -> str:
    return f"❌ {msg}"


def info(msg: str) -> str:
    return f"👉 {msg}"
