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

# The one brand shown on every extracted file/summary. Owner can override via
# the CREDIT env var; otherwise this is the default brand.
BRAND = "CLAT OWNER"


def credit(name: str = "") -> str:
    """Brand/credit string for 'Extracted by' lines.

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
