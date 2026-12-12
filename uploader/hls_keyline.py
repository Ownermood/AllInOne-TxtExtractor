"""Inline-key HLS helpers (no heavy deps, so they stay unit-testable).

A TXT line may carry a plain AES-128 key for an Origin/encrypted lecture:

    Title: <m3u8-url>*<32-hex-key>

The key is used exactly as given to decrypt that one video. Nothing here
fetches a key from a URI and nothing unwraps or derives a portal/wrapped key.
"""
from __future__ import annotations

import re
from urllib.parse import urljoin

from Crypto.Cipher import AES

_HEX32_RE = re.compile(r"[0-9a-f]{32}")


def parse_inline_hls_key(url: str):
    """Split a trailing ``*<32hex>`` inline AES-128 key from a plain HLS (.m3u8)
    line. Returns (clean_url, key_hex_or_None). appx/encrypted/dragoapi/childId
    links are left untouched (they carry their own *key handling)."""
    if not url or "*" not in url or ".m3u8" not in url.lower():
        return url, None
    low = url.lower()
    if any(m in low for m in ("encrypted.m", "appx", "dragoapi", "childid")):
        return url, None
    base, _, tail = url.rpartition("*")
    tail = tail.strip().lower()
    if _HEX32_RE.fullmatch(tail) and ".m3u8" in base.lower():
        return base.strip(), tail
    return url, None


def unpad_pkcs7(data: bytes) -> bytes:
    if not data:
        return data
    pad = data[-1]
    if 1 <= pad <= 16 and len(data) >= pad and all(b == pad for b in data[-pad:]):
        return data[:-pad]
    return data


def hls_decrypt_with_key(playlist_text: str, base_url: str, key_hex: str, seg_fetch) -> bytes:
    """Decrypt an AES-128-CBC HLS playlist using a USER-SUPPLIED plain key.

    The key is used exactly as given; nothing is fetched from a key URI and no
    portal/wrapped key is unwrapped or derived. ``seg_fetch(abs_url) -> bytes``.
    IV comes from the playlist's #EXT-X-KEY IV when present, else each segment's
    media-sequence number (per the HLS spec). Returns concatenated plaintext.
    """
    key_bytes = bytes.fromhex(key_hex)
    lines = [ln.strip() for ln in playlist_text.splitlines() if ln.strip()]
    iv = None
    media_seq = 0
    seg_urls: list[str] = []
    for ln in lines:
        if ln.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            try:
                media_seq = int(ln.split(":", 1)[1].strip())
            except ValueError:
                media_seq = 0
        elif ln.startswith("#EXT-X-KEY"):
            m = re.search(r"IV=0x([0-9a-fA-F]+)", ln)
            if m:
                iv = bytes.fromhex(m.group(1).zfill(32))
        elif not ln.startswith("#"):
            seg_urls.append(urljoin(base_url, ln))
    out = bytearray()
    for idx, su in enumerate(seg_urls):
        raw = seg_fetch(su)
        if not raw:
            continue
        if len(raw) % 16 == 0:
            seg_iv = iv if iv is not None else (media_seq + idx).to_bytes(16, "big")
            out += unpad_pkcs7(AES.new(key_bytes, AES.MODE_CBC, seg_iv).decrypt(raw))
        else:
            out += raw
    return bytes(out)
