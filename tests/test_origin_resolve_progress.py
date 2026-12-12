"""Large-batch export: resolve_stream_urls_batch reports live progress so a big
Origin batch (hundreds of links) never shows a frozen "Resolving links..." message.

Behavioural tests run the real resolve method on a fake client (network stubbed).
Static tests confirm og_export_txt drives one edited progress message off that callback.
"""
import ast
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "uploader"))

import origin_client  # noqa: E402

HANDLER = open(os.path.join(ROOT, "uploader", "origin_handler.py"), encoding="utf-8").read()


def _make_client():
    """A client with no network: skip __init__, stub the two fetch calls."""
    oc = origin_client.OriginClient.__new__(origin_client.OriginClient)
    oc.course_id = "course1"

    def _fetch_item_stream_info(vid, cid, item_type="video"):
        return ("ok", f"https://v/{vid}.m3u8")

    def _fetch_pdf_info(vid, cid):
        return (f"https://p/{vid}.pdf", f"pass-{vid}")

    oc._fetch_item_stream_info = _fetch_item_stream_info
    oc._fetch_pdf_info = _fetch_pdf_info
    return oc


def _big_batch(n_vid=200, n_pdf=250):
    items = []
    for i in range(n_vid):
        items.append({"id": f"v{i}", "course_id": "course1", "item_type": "video", "title": f"Lec {i}"})
    for i in range(n_pdf):
        items.append({"id": f"p{i}", "course_id": "course1", "item_type": "pdf", "title": f"Pdf {i}"})
    return items


class ResolveProgressBehaviour(unittest.TestCase):
    def test_all_links_resolved_and_progress_reaches_total(self):
        oc = _make_client()
        items = _big_batch()
        total = len(items)
        calls = []
        oc.resolve_stream_urls_batch(items, progress=lambda d, t: calls.append((d, t)))

        # every item got a stream_url; pdfs kept their password
        self.assertTrue(all(it.get("stream_url") for it in items))
        self.assertTrue(all(it.get("pdf_password") for it in items if it["item_type"] == "pdf"))

        # progress was reported, ended exactly at total, and never went backwards
        self.assertTrue(calls, "progress callback never fired")
        self.assertEqual(calls[-1], (total, total))
        dones = [d for d, _ in calls]
        self.assertEqual(dones, sorted(dones))
        self.assertEqual(max(dones), total)
        self.assertTrue(all(t == total for _, t in calls))

    def test_progress_optional_backwards_compatible(self):
        """Old callers that pass no progress still work."""
        oc = _make_client()
        items = _big_batch(5, 5)
        out = oc.resolve_stream_urls_batch(items)  # no progress arg
        self.assertTrue(all(it.get("stream_url") for it in out))

    def test_nothing_to_resolve_reports_full(self):
        oc = _make_client()
        items = [{"id": "v0", "item_type": "video", "stream_url": "https://already/there"}]
        calls = []
        oc.resolve_stream_urls_batch(items, progress=lambda d, t: calls.append((d, t)))
        self.assertEqual(calls[-1], (len(items), len(items)))

    def test_progress_exception_does_not_break_resolve(self):
        oc = _make_client()
        items = _big_batch(10, 10)

        def _bad(d, t):
            raise RuntimeError("callback boom")

        # must not propagate; links still resolve
        oc.resolve_stream_urls_batch(items, progress=_bad)
        self.assertTrue(all(it.get("stream_url") for it in items))


class ResolveSignature(unittest.TestCase):
    def test_signature_accepts_progress_and_uses_as_completed(self):
        src = open(os.path.join(ROOT, "uploader", "origin_client.py"), encoding="utf-8").read()
        tree = ast.parse(src)
        found = None
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "resolve_stream_urls_batch":
                found = node
                break
        self.assertIsNotNone(found)
        arg_names = [a.arg for a in found.args.args]
        self.assertIn("progress", arg_names)
        body_src = ast.get_source_segment(src, found)
        self.assertIn("as_completed", body_src)


class ExportHandlerWiring(unittest.TestCase):
    def test_export_drives_live_progress_message(self):
        # resolve is handed the progress callback
        self.assertIn("resolve_stream_urls_batch, all_vids, _on_progress", HANDLER)
        # a background task + poll loop edits one status message with the running count
        self.assertIn("resolve_task = asyncio.create_task", HANDLER)
        self.assertIn("while not resolve_task.done():", HANDLER)
        self.assertIn("Resolving links... {d}/{tot}", HANDLER)
        self.assertIn("await status.edit_text", HANDLER)
        # change-detection guard so we don't spam edits / hit MESSAGE_NOT_MODIFIED
        self.assertIn("if d != _last_shown:", HANDLER)


def _handler_block(name: str) -> str:
    """Source of a single `if data == "<name>":` branch up to the next og_ branch."""
    start = HANDLER.index(f'if data == "{name}":')
    rest = HANDLER[start + 1:]
    nxt = []
    for marker in ('\n        if data == "og_', '\n        if data.startswith("og_'):
        i = rest.find(marker)
        if i != -1:
            nxt.append(i)
    end = (start + 1 + min(nxt)) if nxt else len(HANDLER)
    return HANDLER[start:end]


class TimeoutMessageIsolation(unittest.TestCase):
    """The big-batch export cannot raise 'Video tool timed out' — that message belongs
    only to the Video Tool's 120s input-wait (og_tool_video), which is unrelated to the
    batch resolve. No overall/wrapper timeout wraps the resolve, so a 739-link batch
    (however slow) can never trigger it."""

    def test_export_block_has_no_input_wait_or_wrapper_timeout(self):
        block = _handler_block("og_export_txt")
        self.assertNotIn("client.ask", block)
        self.assertNotIn("bot.ask", block)
        self.assertNotIn("wait_for", block)
        self.assertNotIn("timed out", block)

    def test_timeout_message_only_in_video_tool_input_wait(self):
        # the string exists exactly once, inside og_tool_video, guarded by asyncio.TimeoutError
        self.assertEqual(HANDLER.count("Video tool timed out"), 1)
        video_block = _handler_block("og_tool_video")
        self.assertIn("Video tool timed out", video_block)
        self.assertIn("except asyncio.TimeoutError:", video_block)
        self.assertIn("client.ask", video_block)  # it comes from the user-input wait

    def test_resolve_has_no_overall_timeout_wrapper(self):
        # resolve is awaited directly / via create_task, never wrapped in asyncio.wait_for
        self.assertNotIn("wait_for(asyncio.to_thread(oc.resolve_stream_urls_batch", HANDLER)
        self.assertNotIn("wait_for(resolve_task", HANDLER)


if __name__ == "__main__":
    unittest.main()
