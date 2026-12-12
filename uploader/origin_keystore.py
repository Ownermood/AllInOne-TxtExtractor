"""Origin/Graphy saved plain-key store.

The user obtains the plain 16-byte AES key for a lecture officially from the
Origin owner and saves it here once (per video id). During extraction the saved
plain key is tried as the first decryption candidate, so the lecture no longer
depends on the portal returning a usable key.

This module ONLY stores and returns keys the user supplies. It does not derive,
unwrap or decode any portal/wrapped key.

Storage: MongoDB collection `origin_keys` when the main db is connected to Mongo,
otherwise a local JSON file (ORIGIN_KEYS_FILE, default origin_keys.json). The
schema is the same either way: {"vid": <lower-case id>, "key": <32 hex>}.
"""
from __future__ import annotations

import json
import os
import re
import threading
from typing import Optional

HEX32_RE = re.compile(r"^[0-9a-fA-F]{32}$")
# Split a "videoId:hexkey" / "kid:key" line on the first : = , whitespace or tab.
_LINE_SPLIT_RE = re.compile(r"[\s:=,]+")

_LOCAL_PATH = (os.getenv("ORIGIN_KEYS_FILE") or "origin_keys.json").strip() or "origin_keys.json"
_lock = threading.RLock()


def _norm_vid(vid: str) -> str:
    return (vid or "").strip().lower()


def _norm_key(hexkey: str) -> str:
    return (hexkey or "").strip().lower()


def _mongo_coll():
    """Return the `origin_keys` Mongo collection, or None when on local fallback."""
    try:
        from db import db as main_db  # same instance the rest of the bot uses
        mdb = getattr(main_db, "db", None)
        if mdb is not None:
            return mdb["origin_keys"]
    except Exception:
        pass
    return None


def _load_local() -> dict[str, str]:
    try:
        with open(_LOCAL_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {str(k).lower(): str(v).lower() for k, v in data.items()}
    except FileNotFoundError:
        return {}
    except Exception:
        return {}
    return {}


def _save_local(data: dict[str, str]) -> None:
    tmp = _LOCAL_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    os.replace(tmp, _LOCAL_PATH)


def set_key(video_id: str, hexkey: str) -> bool:
    """Save/overwrite the plain key (32 hex) for a video id. Returns False if the
    key is not valid 32-hex."""
    vid = _norm_vid(video_id)
    key = _norm_key(hexkey)
    if not vid or not HEX32_RE.fullmatch(key):
        return False
    with _lock:
        coll = _mongo_coll()
        if coll is not None:
            coll.update_one({"vid": vid}, {"$set": {"vid": vid, "key": key}}, upsert=True)
            return True
        data = _load_local()
        data[vid] = key
        _save_local(data)
        return True


def get_key(video_id: str) -> Optional[bytes]:
    """Return the saved plain 16-byte key for a video id, or None."""
    vid = _norm_vid(video_id)
    if not vid:
        return None
    with _lock:
        coll = _mongo_coll()
        if coll is not None:
            doc = coll.find_one({"vid": vid})
            key = (doc or {}).get("key") if doc else None
        else:
            key = _load_local().get(vid)
    if key and HEX32_RE.fullmatch(key):
        try:
            return bytes.fromhex(key)
        except ValueError:
            return None
    return None


def remove_key(video_id: str) -> bool:
    """Delete a saved key. Returns True if something was removed."""
    vid = _norm_vid(video_id)
    if not vid:
        return False
    with _lock:
        coll = _mongo_coll()
        if coll is not None:
            return coll.delete_one({"vid": vid}).deleted_count > 0
        data = _load_local()
        if vid in data:
            del data[vid]
            _save_local(data)
            return True
        return False


def list_keys() -> dict[str, str]:
    """Return all saved {video_id: hexkey}."""
    with _lock:
        coll = _mongo_coll()
        if coll is not None:
            return {str(d.get("vid")): str(d.get("key")) for d in coll.find({}) if d.get("vid")}
        return dict(_load_local())


def count() -> int:
    with _lock:
        coll = _mongo_coll()
        if coll is not None:
            try:
                return int(coll.count_documents({}))
            except Exception:
                return len(list(coll.find({})))
        return len(_load_local())


def import_text(text: str) -> dict[str, int]:
    """Bulk-add keys from a text blob.

    Each non-empty, non-comment line is `videoId:hexkey` (also accepts =, comma,
    tab or spaces as the separator; `kid:key` lines store under the kid token).
    Returns counts: added (new), updated (overwritten), skipped (bad/duplicate-in-file).
    """
    added = updated = skipped = 0
    existing = list_keys()
    seen_in_file: set[str] = set()
    batch: dict[str, str] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        parts = [p for p in _LINE_SPLIT_RE.split(line) if p]
        if len(parts) < 2:
            skipped += 1
            continue
        vid = _norm_vid(parts[0])
        key = _norm_key(parts[1])
        if not vid or not HEX32_RE.fullmatch(key):
            skipped += 1
            continue
        if vid in seen_in_file:
            skipped += 1
            continue
        seen_in_file.add(vid)
        batch[vid] = key
        if vid in existing:
            if existing[vid] != key:
                updated += 1
            else:
                skipped += 1
        else:
            added += 1
    # Persist the batch efficiently.
    with _lock:
        coll = _mongo_coll()
        if coll is not None:
            for vid, key in batch.items():
                coll.update_one({"vid": vid}, {"$set": {"vid": vid, "key": key}}, upsert=True)
        elif batch:
            data = _load_local()
            data.update(batch)
            _save_local(data)
    return {"added": added, "updated": updated, "skipped": skipped}
