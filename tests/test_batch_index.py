"""End-of-batch index: nested, clickable list — each subject a bold link to its
first file, its files listed as links in a <blockquote> — then 'Done ✅'.

_msg_link, _nested_index_messages and _post_topic_index are read straight from
uploader/drm_handler.py so the bot's Telegram libraries are not needed. Also
checks that the per-file capture (subject + title) is wired for channels/PDF-only
batches that create no forum topic / header / pin, and that send_vid returns its
message.
"""
import asyncio
import ast
import html as _html
import os
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRM = open(os.path.join(ROOT, "uploader", "drm_handler.py"), encoding="utf-8").read()
SAINI = open(os.path.join(ROOT, "uploader", "saini.py"), encoding="utf-8").read()

_SMALL_CAPS = str.maketrans("abcdefghijklmnopqrstuvwxyz", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀsᴛᴜᴠᴡxʏᴢ")


def _extract(*names):
    tree = ast.parse(DRM)
    ns = {"_html": _html, "_SMALL_CAPS": _SMALL_CAPS,
          "ParseMode": types.SimpleNamespace(HTML="html")}
    want = set(names)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in want:
            exec(ast.get_source_segment(DRM, node), ns)
    return ns


_NS = _extract("_msg_link", "_nested_index_messages", "_post_topic_index")
_msg_link = _NS["_msg_link"]
_nested_index_messages = _NS["_nested_index_messages"]
_post_topic_index = _NS["_post_topic_index"]


class _FakeBot:
    def __init__(self, username=None):
        self._username = username
        self.sent = []  # list of text strings sent to the channel

    async def get_chat(self, cid):
        return types.SimpleNamespace(username=self._username)

    async def send_message(self, chat_id, text, **kw):
        self.sent.append(text)
        return types.SimpleNamespace(id=len(self.sent))


class MsgLinkTests(unittest.TestCase):
    def test_private_supergroup(self):
        self.assertEqual(_msg_link(-1001234567890, None, 42), "https://t.me/c/1234567890/42")

    def test_public_username(self):
        self.assertEqual(_msg_link(-100999, "mychan", 7), "https://t.me/mychan/7")

    def test_plain_chat_is_none(self):
        self.assertIsNone(_msg_link(12345, None, 9))

    def test_no_msg_id_is_none(self):
        self.assertIsNone(_msg_link(-1001234567890, None, None))


class PostTopicIndexTests(unittest.TestCase):
    def _run(self, bot, batch, subjects):
        asyncio.run(_post_topic_index(bot, -1001234567890, batch, subjects))

    def test_nested_subject_and_child_links_and_done(self):
        bot = _FakeBot(username=None)
        subjects = [
            ("Class Schedule", 101, [("Orientation", 101), ("Week 1 Plan", 102)]),
            ("Mock Tests", 150, [("Mock 01", 150)]),
            ("Videos", 200, [("Intro", 200)]),
        ]
        self._run(bot, "CLAT Conquerors", subjects)
        body = "\n".join(bot.sent)
        # small-caps header
        self.assertIn("batch".translate(_SMALL_CAPS), body)
        # subject = bold link to its first file
        self.assertIn('<b><a href="https://t.me/c/1234567890/101">', body)
        self.assertIn("class schedule".translate(_SMALL_CAPS), body)
        # files listed as links inside a quote block (plain title, not small-caps)
        self.assertIn("<blockquote>", body)
        self.assertIn('<a href="https://t.me/c/1234567890/102">Week 1 Plan</a>', body)
        self.assertEqual(bot.sent[-1], "Done ✅")

    def test_subject_without_children_is_just_bold_link(self):
        bot = _FakeBot(username=None)
        self._run(bot, "B", [("Legal", 5, [])])
        body = "\n".join(bot.sent)
        self.assertIn('<b><a href="https://t.me/c/1234567890/5">', body)
        self.assertNotIn("<blockquote>", body)

    def test_public_channel_uses_username_links(self):
        bot = _FakeBot(username="clatvision")
        self._run(bot, "B", [("Legal", 5, [("Note 1", 5)])])
        self.assertIn('<a href="https://t.me/clatvision/5">', "\n".join(bot.sent))

    def test_splits_across_messages_over_limit(self):
        bot = _FakeBot(username=None)
        subjects = [(f"Subject Number {i}", 1000 + i, [(f"File {i}", 1000 + i)]) for i in range(200)]
        self._run(bot, "Big Batch", subjects)
        # header+entries exceed the per-message limit -> more than one index message, then Done ✅
        index_msgs = [t for t in bot.sent if t != "Done ✅"]
        self.assertGreater(len(index_msgs), 1)
        self.assertEqual(bot.sent[-1], "Done ✅")

    def test_one_subject_with_many_files_splits_with_contd(self):
        # a single subject whose file list overflows one message is split, later parts marked "(contd)"
        kids = [(f"Lecture {i:03d}", 2000 + i) for i in range(400)]
        msgs = _nested_index_messages("Huge Subject", [("Huge Subject", 2000, kids)],
                                      lambda mid: f"https://t.me/c/1234567890/{mid}", limit=3800)
        self.assertGreater(len(msgs), 1)
        self.assertTrue(any("(contd)" in m for m in msgs))
        for m in msgs:
            self.assertLessEqual(len(m), 4096)

    def test_empty_subjects_posts_nothing(self):
        bot = _FakeBot()
        self._run(bot, "B", [])
        self.assertEqual(bot.sent, [])


class WiringTests(unittest.TestCase):
    def test_capture_wired(self):
        self.assertIn("subject_first_msg = {}", DRM)
        self.assertIn("subject_children = {}", DRM)
        self.assertIn("def _mark_subject(topic, msg, title=None):", DRM)
        # per-file capture feeds the nested index, with a flat fallback at batch end
        self.assertIn("_subjects = [(name, kids[0][1], kids) for name, kids in subject_children.items() if kids]", DRM)
        self.assertIn("_post_topic_index(bot, channel_id, b_name, _subjects)", DRM)
        # index is posted before the COMPLETED card
        self.assertLess(DRM.index("_post_topic_index(bot, channel_id, b_name, _subjects)"),
                        DRM.index('ui.card(\n            "✅ COMPLETED"'))

    def test_background_uploads_carry_subject_and_title(self):
        # the background PDF and video jobs (the path that missed the index before) now carry subject+title
        self.assertEqual(DRM.count("subject=cur_topic, title=v_name)"), 2)
        self.assertIn("_mark_subject(_subj, _sent, _title)", DRM)

    def test_video_and_doc_sites_marked(self):
        self.assertIn("_mark_subject(cur_topic, await helper.send_vid(", DRM)
        self.assertGreaterEqual(DRM.count("_mark_subject(cur_topic, copy)"), 5)

    def test_completed_summary_is_card(self):
        self.assertIn('ui.card(\n            "✅ COMPLETED"', DRM)
        self.assertNotIn("•°✅ Completed ✅°•", DRM)

    def test_send_vid_returns_message(self):
        self.assertIn("result_msg = None", SAINI)
        self.assertIn("return result_msg", SAINI)
        self.assertIn("result_msg = result_msg or await send_video_with_fallback(bot,", SAINI)


if __name__ == "__main__":
    unittest.main()
