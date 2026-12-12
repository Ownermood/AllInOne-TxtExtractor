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
