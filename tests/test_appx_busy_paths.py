"""Live-log regressions (Dec 13, 12MTC course 142 on main ab822f7).

1. The subject-list call was busy, so appex_v3 said "server is busy" and gave
   up without ever trying the paced folder walk that 12MTC 142 needs.
2. The old long waits (15s, 30s ... 90s) lived on in appex_v3.
3. ClassPlus Direct (/cpd) took a /done reply as its TXT file and crashed with
   "This message doesn't contain any downloadable media".

appex_v3 / cpd import pyrogram, so these are source checks; the wait policy
itself is tested for real through appx_folder.busy_wait.
"""
import ast
import importlib.util
import os
import unittest

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_spec = importlib.util.spec_from_file_location(
    "appx_folder", os.path.join(_ROOT, "Extractor", "core", "appx_folder.py"))
af = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(af)


def _src(*parts):
    with open(os.path.join(_ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class BusyWaitPolicy(unittest.TestCase):
    def test_retry_after_is_used_exactly(self):
        self.assertEqual(af.busy_wait("7", 1), 7)
        self.assertEqual(af.busy_wait(" 30 ", 4), 30)

    def test_retry_after_capped(self):
        self.assertEqual(af.busy_wait("900", 1), 120)

    def test_short_backoff_without_retry_after(self):
        self.assertEqual([af.busy_wait("", a) for a in range(1, 11)],
                         [2, 4, 6, 8, 10, 12, 14, 15, 15, 15])
        self.assertEqual(af.busy_wait(None, 1), 2)
        self.assertEqual(af.busy_wait("soon", 2), 4)


class AppexV3BusyPath(unittest.TestCase):
    src = _src("Extractor", "modules", "appex_v3.py")

    def test_parses(self):
        ast.parse(self.src)

    def test_busy_subject_list_falls_back_to_folder_walk_first(self):
        i = self.src.index("elif walk_failed:")
        branch = self.src[i:self.src.index("else:", i)]
        fb = branch.index("_fallback_v2(")
        msg = branch.index("the app server is busy")
        self.assertLess(fb, msg, "folder walk must be tried before saying 'busy'")
        self.assertIn("if not _ok:", branch[fb:msg])

    def test_waits_use_shared_short_policy(self):
        self.assertIn("from Extractor.core.appx_folder import busy_wait", self.src)
        self.assertNotIn("min(15 * _attempt, 90)", self.src)
        self.assertNotIn("min(5 * attempt, 60)", self.src)
        fj = self.src[self.src.index("async def fetch_json"):self.src.index("async def handle_course")]
        self.assertIn("busy_wait(", fj)
        self.assertIn("on_wait", fj)

    def test_subject_call_shows_busy_countdown(self):
        i = self.src.index("allsubjectfrmlivecourseclass")
        self.assertIn("on_wait=_busy_card", self.src[i:i + 300])
        self.assertIn("retrying in {_w}s", self.src)


class CpdCancel(unittest.TestCase):
    def test_non_file_reply_cancels_instead_of_crashing(self):
        src = _src("Extractor", "modules", "cpd.py")
        ast.parse(src)
        chk = src.index('getattr(input, "document", None)')
        dl = src.index("await input.download()")
        self.assertLess(chk, dl)
        self.assertIn("Cancelled", src[chk:dl])


if __name__ == "__main__":
    unittest.main()
