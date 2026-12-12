"""
Smart AppX input resolver.

Accepts anything the user pastes — a full website URL, an API host (with or
without https:// and trailing slash), or just an app name — and resolves it to
the correct AppX API host using the local `appxapis.json` index (2000+ apps).

No network calls, no login, no probing — this only normalizes the input and
looks it up in the same index the "Find AppX API" and A–Z directory already use.

resolve_appx(raw) -> (status, api_host, display_name, candidates)
  status == "ok"   -> api_host + display_name are set; candidates is []
  status == "many" -> candidates is a list of (index, name, api_host) to pick
  status == "none" -> nothing matched; api_host="" ; candidates is []

`index` in a candidate is the position in appxapis.json, which matches
start.py's `_APPX_LIST`, so an `appidx_<index>` button reuses the existing
tested launcher.
"""
import json
import os
import re

# AppX backend API domains (an input ending in one of these, and containing
# "api", is treated as an already-resolved API host).
_BACKEND_DOMAINS = (
    "classx.co.in",
    "akamai.net.in",
    "teachx.in",
    "appx.co.in",
    "cloudflare.net.in",
)

# Common website TLD tokens to strip when deriving a brand label from a URL.
_TLD_TOKENS = {
    "com", "in", "co", "org", "net", "app", "io", "edu", "info",
    "live", "xyz", "online", "site", "shop", "me", "biz", "us",
}

# Integer <-> English word (0–99, no spaces) so "12" matches "twelve" etc.
_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven",
         "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
         "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
         "eighty", "ninety"]


def _int_to_word(n: int) -> str:
    if n < 0 or n > 99:
        return ""
    if n < 20:
        return _ONES[n]
    t, o = divmod(n, 10)
    return _TENS[t] + (_ONES[o] if o else "")


_WORD_TO_INT = {}
for _i in range(100):
    _w = _int_to_word(_i)
    if _w:
        _WORD_TO_INT[_w] = _i
# longest words first so "seventeen" isn't eaten by "seven"
_WORD_KEYS = sorted(_WORD_TO_INT, key=len, reverse=True)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _swap_variants(n: str) -> set:
    """Normalized string + digit<->word swapped forms."""
    out = {n}
    if not n:
        return out
    # digit runs -> word (whole-number value when <=99, else per-digit)
    def _d2w(m):
        v = int(m.group())
        w = _int_to_word(v)
        return w if w else "".join(_ONES[int(d)] for d in m.group())
    out.add(re.sub(r"\d+", _d2w, n))
    # words -> digits (longest first)
    w = n
    for word in _WORD_KEYS:
        if word in w:
            w = w.replace(word, str(_WORD_TO_INT[word]))
    out.add(w)
    return {x for x in out if x}


def _api_host(api: str) -> str:
    """Strip scheme/trailing slash from an index 'api' value -> bare host."""
    h = re.sub(r"^https?://", "", (api or "").strip(), flags=re.I)
    return h.split("/")[0].strip().strip(".").lower()


def _api_prefix(host: str) -> str:
    """Brand part of an API host: drop backend domain + trailing 'api'."""
    label = host.split(".")[0]  # e.g. minutes12toclatapi
    label = _norm(label)
    if label.endswith("api"):
        label = label[:-3]
    return label


def _name_from_host(host: str) -> str:
    pref = _api_prefix(host)
    return pref.capitalize() if pref else host


# ── Build the normalized index once at import ────────────────────────────────
_INDEX = []  # list of dicts: {idx, name, api_host, variants:set}


def _json_path() -> str:
    if os.path.exists("appxapis.json"):
        return "appxapis.json"
    return os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "appxapis.json")
    )


def _load_index() -> None:
    global _INDEX
    if _INDEX:
        return
    try:
        with open(_json_path(), "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        _INDEX = []
        return
    built = []
    for idx, item in enumerate(raw):
        name = str(item.get("name", "") or "")
        host = _api_host(str(item.get("api", "") or ""))
        if not host:
            continue
        variants = _swap_variants(_norm(name)) | _swap_variants(_api_prefix(host))
        built.append({"idx": idx, "name": name, "api_host": host,
                      "variants": {v for v in variants if len(v) >= 3}})
    _INDEX = built


_load_index()


def _derive_label(host: str) -> str:
    """Brand label from a website host (strip TLD tokens)."""
    parts = [p for p in host.split(".") if p]
    while len(parts) > 1 and parts[-1] in _TLD_TOKENS:
        parts.pop()
    return parts[-1] if parts else host


def resolve_appx(raw: str):
    s = (raw or "").strip()
    if not s:
        return ("none", "", "", [])

    # normalize to a bare host/label
    host = re.sub(r"^https?://", "", s, flags=re.I).strip()
    host = host.split("/")[0].split("?")[0].strip().strip(".").lower()
    if not host:
        return ("none", "", "", [])

    # already an AppX API host?  (ends in a backend domain and contains 'api')
    if any(host.endswith(d) for d in _BACKEND_DOMAINS) and "api" in host:
        return ("ok", host, _name_from_host(host), [])

    # derive the brand label and search the index
    label = _derive_label(host)
    q_label = _norm(label)
    q_full = _norm(host.replace(".", ""))
    queries = _swap_variants(q_label) | _swap_variants(q_full)
    queries = {q for q in queries if len(q) >= 3}
    if not queries:
        return ("none", "", "", [])

    _load_index()
    scored = []
    for e in _INDEX:
        best = 0
        for q in queries:
            for ev in e["variants"]:
                if q == ev:
                    best = 100
                    break
                if len(q) >= 5 and (q in ev or ev in q):
                    best = max(best, min(len(q), len(ev)))
            if best == 100:
                break
        if best > 0:
            scored.append((best, e))

    if not scored:
        return ("none", "", "", [])

    scored.sort(key=lambda x: -x[0])
    exact = [e for sc, e in scored if sc == 100]
    if len(exact) == 1:
        e = exact[0]
        return ("ok", e["api_host"], e["name"], [])
    if exact:
        cands = [(e["idx"], e["name"], e["api_host"]) for e in exact[:8]]
        return ("many", "", "", cands)

    good = [e for sc, e in scored if sc >= 5][:8]
    if len(good) == 1:
        e = good[0]
        return ("ok", e["api_host"], e["name"], [])
    if good:
        cands = [(e["idx"], e["name"], e["api_host"]) for e in good]
        return ("many", "", "", cands)

    return ("none", "", "", [])
