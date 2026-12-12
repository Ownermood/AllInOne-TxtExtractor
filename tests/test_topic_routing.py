"""Uploader progress/notice routing into the lecture's forum topic.

In a forum group every per-lecture notice (download progress, retry, failure,
DRM-skip, decrypt status) must be sent with message_thread_id=upload_thread_id
so it lands in that lecture's topic, not the group's General. When the group
is not a forum, upload_thread_id is None, so the same calls are harmless.

Also checks the progress text moved to the shared ux.card style (ui.card) and
that the old inline "<i><b>…Downloading</b></i>" banners are gone. Static,
source-level checks — the bot's Telegram libraries are not needed.
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = open(os.path.join(ROOT, "uploader", "drm_handler.py"), encoding="utf-8").read()
UI = open(os.path.join(ROOT, "uploader", "ui.py"), encoding="utf-8").read()


class TopicRoutingTests(unittest.TestCase):
    def test_no_progress_send_without_thread_id(self):
        # Every "prog = ... send_message(channel_id, Show, ...)" must route to the topic.
        bad = re.findall(r"prog = await bot\.send_message\(channel_id, Show, disable_web_page_preview=True\)", SRC)
        self.assertEqual(bad, [], "a Show progress send is missing message_thread_id")
        routed = re.findall(r"prog = await bot\.send_message\(channel_id, Show, message_thread_id=upload_thread_id,", SRC)
        self.assertGreaterEqual(len(routed), 5, "expected the video progress sends to route to the topic")

    def test_retry_notice_routes_to_topic(self):
        # The in-loop retry notice (uses name1) must carry the topic id.
        self.assertNotIn(
            "f'🔄 **Retrying {attempt}/3**\\n**Name** =>> `{str(count).zfill(3)} {name1}`')",
            SRC,
            "an in-loop retry notice is missing message_thread_id",
        )
        self.assertIn(
            "f'🔄 **Retrying {attempt}/3**\\n**Name** =>> `{str(count).zfill(3)} {name1}`', message_thread_id=upload_thread_id)",
            SRC,
        )

    def test_failure_notices_route_to_topic(self):
        # No in-loop "…Failed…{name1}…" send may end without the topic id.
        for label in ("Downloading Failed", "PDF Download Failed", "HLS Download Failed", "ZIP Processing Failed"):
            # a per-item failure referencing name1 and {url}, ending straight at disable_web_page_preview (no thread id)
            pat = r"\*\*" + re.escape(label) + r"\*\*.{0,200}?\{name1\}.{0,200}?\{diagnose_failure\(e, url\)\}', disable_web_page_preview=True\)"
            self.assertFalse(re.search(pat, SRC, re.S), f"{label} notice (name1) is missing message_thread_id")

    def test_drm_skip_and_decrypt_route_to_topic(self):
        self.assertIn('ui.card("🔒 DRM VIDEO — SKIPPED"', SRC)
        self.assertRegex(SRC, r'DRM VIDEO — SKIPPED".{0,80}?message_thread_id=upload_thread_id')
        self.assertRegex(SRC, r'DECRYPTING CLASSPLUS VIDEO".{0,80}?message_thread_id=upload_thread_id')

    def test_progress_uses_card_style_not_old_banner(self):
        for old in (
            "<i><b>Video Downloading</b></i>",
            "XOR Encrypted Video Downloading",
            "HLS Live Stream Downloading",
            "ZIP→Video Processing",
            "Downloading Appx Encrypted PDF",
            "Downloading Cloudflare PDF",
        ):
            self.assertNotIn(old, SRC, f"old progress banner still present: {old}")
        self.assertIn('ui.card("⏳ VIDEO DOWNLOADING"', SRC)
        self.assertIn('ui.card("⏳ XOR ENCRYPTED VIDEO"', SRC)
        self.assertIn('ui.card("⏳ HLS LIVE STREAM"', SRC)

    def test_ui_has_card_helpers(self):
        for name in ("def card(", "def working(", "def ok(", "def fail(", "def info(", "LINE ="):
            self.assertIn(name, UI, f"ui.py missing {name}")


if __name__ == "__main__":
    unittest.main()
