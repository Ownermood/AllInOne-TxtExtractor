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
    def test_live_progress_helper_drives_one_edited_message(self):
        # shared helper resolves with the progress callback and edits one status message
        self.assertIn("async def _resolve_links_live", HANDLER)
        self.assertIn("resolve_stream_urls_batch, items, _on_progress", HANDLER)
        self.assertIn("resolve_task = asyncio.create_task", HANDLER)
        self.assertIn("while not resolve_task.done():", HANDLER)
        self.assertIn("Resolving links... {d}/{tot}", HANDLER)
        self.assertIn("await status.edit_text", HANDLER)
        # change-detection guard so we don't spam edits / hit MESSAGE_NOT_MODIFIED
        self.assertIn("if d != last_shown:", HANDLER)

    def test_both_exports_use_the_helper(self):
        self.assertEqual(HANDLER.count("await _resolve_links_live(client, oc, msg.chat.id"), 2)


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

    def test_timeout_belongs_only_to_video_tool_input_wait(self):
        # the Video Tool's timeout line lives only in og_tool_video, guarded by
        # asyncio.TimeoutError, and comes from the user-input wait (client.ask)
        self.assertEqual(HANDLER.count("Video Tool Closed"), 1)
        video_block = _handler_block("og_tool_video")
        self.assertIn("Video Tool Closed", video_block)
        self.assertIn("except asyncio.TimeoutError:", video_block)
        self.assertIn("client.ask", video_block)
        # the old confusing wording is fully removed
        self.assertNotIn("Video tool timed out", HANDLER)

    def test_resolve_has_no_overall_timeout_wrapper(self):
        # resolve is awaited directly / via create_task, never wrapped in asyncio.wait_for
        self.assertNotIn("wait_for(asyncio.to_thread(oc.resolve_stream_urls_batch", HANDLER)
        self.assertNotIn("wait_for(resolve_task", HANDLER)


class QuietCancelOfIdleTool(unittest.TestCase):
    """When the user taps any other menu button, a pending Video/PDF Tool wait is
    cancelled quietly; a genuine 120s timeout shows one clear card line (no 'retry')."""

    def test_waiter_registered_and_cancelled_on_navigation(self):
        self.assertIn("_TOOL_WAITERS", HANDLER)
        # tool branches register the current task
        self.assertEqual(HANDLER.count("_TOOL_WAITERS[msg.chat.id] = asyncio.current_task()"), 2)
        # top of callback cancels a prior pending wait
        self.assertIn("_waiter = _TOOL_WAITERS.pop(msg.chat.id, None)", HANDLER)
        self.assertIn("_waiter.cancel()", HANDLER)
        # tools clean the registry up in finally
        self.assertEqual(HANDLER.count("_TOOL_WAITERS.pop(msg.chat.id, None)"), 3)  # top + 2 finally

    def test_cancel_is_quiet_and_timeout_is_a_card(self):
        # cancellation returns quietly (no message)
        self.assertEqual(HANDLER.count("except asyncio.CancelledError:"), 2)
        # old confusing line is gone; new single card line used
        self.assertNotIn("Open Video / PDF Tools to retry", HANDLER)
        self.assertIn("Video Tool Closed", HANDLER)
        self.assertIn("PDF Tool Closed", HANDLER)


class AllPdfExportOption(unittest.TestCase):
    """'All PDF' button + handler: TXT with only PDF links, subject order, keeps [Pass: ...]."""

    def test_button_present(self):
        self.assertIn('callback_data="og_export_pdf_txt"', HANDLER)
        self.assertIn('"📄 All PDF"', HANDLER)

    def test_handler_filters_pdfs_and_keeps_pass(self):
        block = _handler_block("og_export_pdf_txt")
        # only PDFs
        self.assertIn('pdf_items = [v for v in all_vids if (v.get("item_type") or "").lower() == "pdf"]', HANDLER)
        self.assertIn('if (v.get("item_type") or "").lower() != "pdf":', block)
        self.assertIn("continue", block)
        # keeps the [Pass: ...] marker so upload-side unlock still works
        self.assertIn("[Pass: {v['pdf_password']}]", block)
        # resolves only the PDFs (not the whole batch) with live progress
        self.assertIn("_resolve_links_live(client, oc, msg.chat.id, pdf_items)", block)
        # labelled output + count
        self.assertIn("All PDF", block)
        self.assertIn("📄 PDFs: {len(lines)}", block)

    def test_handler_preserves_subject_order(self):
        # iterate sec_map in its insertion order (subject order), same as og_export_txt
        block = _handler_block("og_export_pdf_txt")
        self.assertIn("for sname, vs in sec_map.items():", block)


if __name__ == "__main__":
    unittest.main()
