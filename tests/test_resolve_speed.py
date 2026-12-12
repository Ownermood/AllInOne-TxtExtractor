"""Origin TXT resolve: bounded, server-adaptive concurrency.

resolve_stream_urls_batch runs up to RESOLVE_WORKERS resolves at once through an
_AdaptiveGate that eases up on clean responses and backs off on 429/5xx. Output
order must stay the subject order, the live progress must still reach the total,
and effective concurrency must never exceed the ceiling. Nothing here rotates
IPs, proxies or accounts.

The real _AdaptiveGate and resolve_stream_urls_batch are AST-extracted so the
module's network imports aren't needed.
"""
import ast
import os
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = open(os.path.join(ROOT, "uploader", "origin_client.py"), encoding="utf-8").read()


def _load():
    tree = ast.parse(SRC)
    ns = {
        "threading": threading, "time": time, "os": os,
        "ThreadPoolExecutor": ThreadPoolExecutor, "as_completed": as_completed,
        "Optional": __import__("typing").Optional,
        "Callable": __import__("typing").Callable,
        "Any": __import__("typing").Any,
    }
    for n in tree.body:
        if isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "").startswith("RESOLVE_"):
            exec(ast.get_source_segment(SRC, n), ns)
        if isinstance(n, ast.ClassDef) and n.name == "_AdaptiveGate":
            exec(ast.get_source_segment(SRC, n), ns)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "OriginClient")
    meth = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
                and n.name == "resolve_stream_urls_batch")
    exec(ast.get_source_segment(SRC, meth), ns)
    return ns


NS = _load()
_AdaptiveGate = NS["_AdaptiveGate"]
resolve = NS["resolve_stream_urls_batch"]


class GateBehaviour(unittest.TestCase):
    def test_starts_at_start(self):
        g = _AdaptiveGate(12, 4, 24)
        self.assertEqual(g._limit, 12)

    def test_backs_off_on_throttle_to_floor(self):
        g = _AdaptiveGate(12, 4, 24)
        for _ in range(10):
            g.acquire(); g.release(throttled=True)
        self.assertEqual(g._limit, 4)        # never below floor

    def test_eases_up_to_ceiling_on_clean_streak(self):
        g = _AdaptiveGate(12, 4, 24)
        for _ in range(8 * 20):
            g.acquire(); g.release(throttled=False)
        self.assertEqual(g._limit, 24)       # never above ceiling

    def test_never_more_active_than_limit(self):
        g = _AdaptiveGate(3, 1, 3)
        peak = {"n": 0}
        cur = {"n": 0}
        lk = threading.Lock()

        def worker():
            g.acquire()
            with lk:
                cur["n"] += 1
                peak["n"] = max(peak["n"], cur["n"])
            time.sleep(0.01)
            with lk:
                cur["n"] -= 1
            g.release(False)

        with ThreadPoolExecutor(max_workers=12) as pool:
            list(as_completed([pool.submit(worker) for _ in range(60)]))
        self.assertLessEqual(peak["n"], 3)


def _make_client(latency=0.0, throttle_first=0):
    import typing
    oc = type("Stub", (), {})()
    oc.course_id = "course1"
    oc._tl = threading.local()
    state = {"n": 0}
    lk = threading.Lock()

    def _bump():
        with lk:
            state["n"] += 1
            return state["n"]

    def _maybe_throttle():
        if throttle_first and _bump() <= throttle_first:
            oc._tl.throttled = True

    def _fetch_item_stream_info(vid, cid, item_type="video"):
        if latency:
            time.sleep(latency)
        _maybe_throttle()
        return ("ok", f"https://v/{vid}.m3u8")

    def _fetch_pdf_info(vid, cid):
        if latency:
            time.sleep(latency)
        _maybe_throttle()
        return (f"https://p/{vid}.pdf", f"pass-{vid}")

    oc._fetch_item_stream_info = _fetch_item_stream_info
    oc._fetch_pdf_info = _fetch_pdf_info
    return oc


def _batch(n=400):
    return [
        {"id": f"x{i}", "course_id": "course1",
         "item_type": ("pdf" if i % 3 == 0 else "video"), "title": f"L{i}"}
        for i in range(n)
    ]


class ResolveBehaviour(unittest.TestCase):
    def test_order_preserved_and_all_resolved(self):
        items = _batch(400)
        out = resolve(_make_client(), items, None)
        self.assertEqual([it["id"] for it in out], [f"x{i}" for i in range(400)])
        self.assertTrue(all(it.get("stream_url") for it in out))

    def test_progress_monotonic_to_total(self):
        items = _batch(300)
        seen = []
        resolve(_make_client(), items, lambda d, t: seen.append((d, t)))
        self.assertTrue(all(seen[i][0] <= seen[i + 1][0] for i in range(len(seen) - 1)))
        self.assertEqual(seen[-1][0], 300)
        self.assertTrue(all(t == 300 for _, t in seen))

    def test_concurrency_bounded_by_ceiling(self):
        items = _batch(200)
        peak = {"n": 0}
        cur = {"n": 0}
        lk = threading.Lock()
        oc = _make_client()
        orig = oc._fetch_item_stream_info

        def tracked(vid, cid, item_type="video"):
            with lk:
                cur["n"] += 1
                peak["n"] = max(peak["n"], cur["n"])
            time.sleep(0.005)
            with lk:
                cur["n"] -= 1
            return orig(vid, cid, item_type)

        oc._fetch_item_stream_info = tracked
        resolve(oc, items, None)
        self.assertLessEqual(peak["n"], NS["RESOLVE_WORKERS"])

    def test_completes_under_throttling(self):
        items = _batch(300)
        out = resolve(_make_client(latency=0.002, throttle_first=120), items, None)
        self.assertEqual([it["id"] for it in out], [f"x{i}" for i in range(300)])
        self.assertTrue(all(it.get("stream_url") for it in out))

    def test_faster_than_serial(self):
        # 150 items at 10ms each: serial would be ~1.5s; bounded-concurrent well under.
        items = _batch(150)
        t0 = time.time()
        resolve(_make_client(latency=0.01), items, None)
        self.assertLess(time.time() - t0, 0.8)


class NoRotation(unittest.TestCase):
    def test_no_proxy_or_account_rotation_in_resolver(self):
        node = next(n for n in ast.parse(SRC).body
                    if isinstance(n, ast.ClassDef) and n.name == "_AdaptiveGate")
        # drop the docstring (prose says it does NOT rotate) and scan real code
        body = list(node.body)
        if (body and isinstance(body[0], ast.Expr)
                and isinstance(getattr(body[0], "value", None), ast.Constant)):
            body = body[1:]
        code = "\n".join(ast.get_source_segment(SRC, b) for b in body).lower()
        for bad in ("proxy", "proxies", "rotate", "ip_pool", "new_account", "requests"):
            self.assertNotIn(bad, code)


if __name__ == "__main__":
    unittest.main()
