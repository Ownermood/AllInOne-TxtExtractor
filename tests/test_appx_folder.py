"""AppX folder-course walk (Extractor/core/appx_folder.py), used by mix.v2_new.

Fake session only: no network, no pyrogram. Shapes mirror what 12MTC's
folder_contentsv2 / fetchVideoDetailsById return (seen Dec 13): listing items
already carry download_link / pdf_link; folders have material_type FOLDER.
"""
import asyncio
import importlib.util
import os
import re
import unittest

_HERE = os.path.dirname(__file__)
_PATH = os.path.abspath(os.path.join(_HERE, "..", "Extractor", "core", "appx_folder.py"))
_spec = importlib.util.spec_from_file_location("appx_folder", _PATH)
af = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(af)


def dec(s):  # stand-in for the AppX AES decrypt: "E(x)" -> "x"
    m = re.fullmatch(r"E\((.*)\)", s or "")
    return m.group(1) if m else ""


def b64(s):
    return "K" + s


class _Resp:
    def __init__(self, status, body=None, headers=None):
        self.status = status
        self._body = body
        self.headers = headers or {}

    async def json(self, content_type=None):
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class FakeSession:
    """routes: url-substring -> list of responses (popped in order; last repeats)."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []
        self.inflight = 0
        self.max_inflight = 0

    def get(self, url, headers=None):
        self.calls.append(url)
        for key, seq in self.routes.items():
            if key in url:
                r = seq.pop(0) if len(seq) > 1 else seq[0]
                return _Tracked(self, r)
        return _Tracked(self, _Resp(404, {}))


class _Tracked:
    def __init__(self, s, r):
        self.s, self.r = s, r

    async def __aenter__(self):
        self.s.inflight += 1
        self.s.max_inflight = max(self.s.max_inflight, self.s.inflight)
        await asyncio.sleep(0.001)
        return self.r

    async def __aexit__(self, *a):
        self.s.inflight -= 1
        return False


async def _nosleep(_):
    return None


def listing(*items):
    return _Resp(200, {"status": 200, "data": list(items)})


def folder(i, t):
    return {"id": i, "Title": t, "material_type": "FOLDER"}


def video(i, t, url):
    return {"id": i, "Title": t, "material_type": "VIDEO", "download_link": f"E({url})"}


def run(coro):
    return asyncio.run(coro)


class WalkTests(unittest.TestCase):
    def _walk(self, sess, **kw):
        return run(af.walk_course(sess, "https://x.api", "142", {}, dec, b64, sleep=_nosleep, **kw))

    def test_tree_uses_listing_links_and_keeps_order(self):
        sess = FakeSession({
            "parent_id=-1": [listing(folder(1, "Home"))],
            "parent_id=1&": [listing(folder(2, "English"), video(10, "Intro", "https://cdn/a.m3u8"))],
            "parent_id=1": [listing(folder(2, "English"), video(10, "Intro", "https://cdn/a.m3u8"))],
            "parent_id=2": [listing(video(11, "L1", "https://cdn/b.m3u8"), video(12, "L2", "https://cdn/c.m3u8"))],
        })
        lines, st = self._walk(sess)
        self.assertEqual(lines, ["L1:https://cdn/b.m3u8", "L2:https://cdn/c.m3u8", "Intro:https://cdn/a.m3u8"])
        self.assertEqual(st["folders"], 3)
        self.assertEqual(st["items"], 3)
        self.assertEqual(st["folders_failed"] + st["items_failed"], 0)
        # No per-item detail calls when the listing already has the link, and
        # folders are never sent to fetchVideoDetailsById.
        self.assertFalse(any("fetchVideoDetailsById" in c for c in sess.calls))

    def test_429_is_waited_out_not_dropped(self):
        busy = _Resp(429, None, {"Retry-After": "2"})
        sess = FakeSession({
            "parent_id=-1": [busy, busy, listing(video(1, "A", "https://cdn/a.m3u8"))],
        })
        waits = []

        async def rec(s):
            waits.append(s)

        lines, st = run(af.walk_course(sess, "https://x.api", "142", {}, dec, b64, sleep=rec))
        self.assertEqual(lines, ["A:https://cdn/a.m3u8"])
        self.assertEqual(waits, [2, 2])
        self.assertFalse(st["root_failed"])

    def test_item_without_link_uses_detail_call_with_key(self):
        bare = {"id": 7, "Title": "Enc", "material_type": "VIDEO"}
        detail = _Resp(200, {"data": {"Title": "Enc", "material_type": "VIDEO",
                                      "encrypted_links": [{"path": "E(https://cdn/e.mkv)", "key": "E(abc)"}]}})
        sess = FakeSession({"parent_id=-1": [listing(bare)], "fetchVideoDetailsById": [detail]})
        lines, st = self._walk(sess)
        self.assertEqual(lines, ["Enc:https://cdn/e.mkv*Kabc"])
        self.assertEqual(sum("fetchVideoDetailsById" in c for c in sess.calls), 1)

    def test_failed_subfolder_counted_rest_kept(self):
        sess = FakeSession({
            "parent_id=-1": [listing(folder(1, "Bad"), video(2, "Ok", "https://cdn/ok.m3u8"))],
            "parent_id=1": [_Resp(503, None)],
        })
        lines, st = self._walk(sess)
        self.assertEqual(lines, ["Ok:https://cdn/ok.m3u8"])
        self.assertEqual(st["folders_failed"], 1)
        self.assertFalse(st["root_failed"])

    def test_root_failure_flagged(self):
        sess = FakeSession({"parent_id=-1": [_Resp(500, None)]})
        lines, st = self._walk(sess)
        self.assertEqual(lines, [])
        self.assertTrue(st["root_failed"])

    def test_concurrency_is_capped(self):
        kids = [folder(100 + i, f"F{i}") for i in range(30)]
        routes = {"parent_id=-1": [listing(*kids)]}
        for i in range(30):
            routes[f"parent_id={100 + i}"] = [listing(video(200 + i, f"V{i}", f"https://cdn/{i}.m3u8"))]
        sess = FakeSession(routes)
        lines, st = self._walk(sess, concurrency=4)
        self.assertEqual(len(lines), 30)
        self.assertLessEqual(sess.max_inflight, 4)

    def test_pdf_lines_unchanged(self):
        pdf = {"id": 5, "Title": "Notes", "material_type": "PDF", "download_link": "E(https://cdn/n.pdf)"}
        vid = {"id": 6, "Title": "Class", "material_type": "VIDEO", "download_link": "E(https://cdn/v.m3u8)",
               "pdf_link": "E(https://cdn/s.pdf)", "pdf_encryption_key": "E(abcdefg)"}
        sess = FakeSession({"parent_id=-1": [listing(pdf, vid)]})
        lines, _ = self._walk(sess)
        # A lecture's attached class-notes PDF is now emitted (old code looked up
        # a misspelled "pdf__encryption_key" and skipped it).
        self.assertEqual(lines, ["Notes:https://cdn/n.pdf", "Class:https://cdn/v.m3u8", "Class:https://cdn/s.pdf"])

    def test_attached_pdf_with_key_and_second_pdf(self):
        vid = {"id": 6, "Title": "Class", "material_type": "VIDEO", "download_link": "E(https://cdn/v.m3u8)",
               "pdf_link": "E(https://cdn/s.pdf)", "pdf_encryption_key": "E(k1)",
               "pdf_link2": "E(https://cdn/t.pdf)", "pdf2_encryption_key": "E(abcdefg)"}
        sess = FakeSession({"parent_id=-1": [listing(vid)]})
        lines, _ = self._walk(sess)
        self.assertEqual(lines, ["Class:https://cdn/v.m3u8", "Class:https://cdn/s.pdf*k1", "Class:https://cdn/t.pdf"])

    def test_busy_folder_is_reread_later_in_its_place(self):
        # Folder 2 stays busy through get_json's 6 tries, then answers after
        # the cool-down. Its lectures must land between A and C, not at the end.
        busy = _Resp(503, None)
        sess = FakeSession({
            "parent_id=-1": [listing(folder(1, "A"), folder(2, "B"), folder(3, "C"))],
            "parent_id=1": [listing(video(11, "A1", "https://cdn/a1.m3u8"))],
            "parent_id=2": [busy] * 6 + [listing(video(21, "B1", "https://cdn/b1.m3u8"),
                                                 video(22, "B2", "https://cdn/b2.m3u8"))],
            "parent_id=3": [listing(video(31, "C1", "https://cdn/c1.m3u8"))],
        })
        waits = []

        async def rec(s):
            waits.append(s)

        lines, st = run(af.walk_course(sess, "https://x.api", "142", {}, dec, b64, sleep=rec, cooldown=20))
        self.assertEqual(lines, ["A1:https://cdn/a1.m3u8", "B1:https://cdn/b1.m3u8",
                                 "B2:https://cdn/b2.m3u8", "C1:https://cdn/c1.m3u8"])
        self.assertEqual(st["folders_failed"] + st["items_failed"], 0)
        self.assertEqual(st["retry_round"], 1)
        self.assertIn(20, waits)  # cool-down before the re-read

    def test_busy_item_detail_is_reread(self):
        bare = {"id": 7, "Title": "Enc", "material_type": "VIDEO"}
        ok = _Resp(200, {"data": {"Title": "Enc", "material_type": "VIDEO",
                                  "download_link": "E(https://cdn/e.m3u8)"}})
        sess = FakeSession({
            "parent_id=-1": [listing(video(1, "A", "https://cdn/a.m3u8"), bare)],
            "fetchVideoDetailsById": [_Resp(429, None)] * 6 + [ok],
        })
        lines, st = self._walk(sess)
        self.assertEqual(lines, ["A:https://cdn/a.m3u8", "Enc:https://cdn/e.m3u8"])
        self.assertEqual(st["items"], 2)
        self.assertEqual(st["items_failed"], 0)

    def test_still_busy_after_all_rounds_is_reported(self):
        sess = FakeSession({
            "parent_id=-1": [listing(folder(1, "Bad"), video(2, "Ok", "https://cdn/ok.m3u8"))],
            "parent_id=1": [_Resp(503, None)],
        })
        lines, st = self._walk(sess, retry_rounds=3)
        self.assertEqual(lines, ["Ok:https://cdn/ok.m3u8"])
        self.assertEqual(st["folders_failed"], 1)
        self.assertEqual(st["retry_round"], 3)
        # 6 tries in the main pass + 6 per re-read round
        self.assertEqual(sum("parent_id=1" in c for c in sess.calls), 24)

    def test_many_busy_folders_all_recovered_in_order(self):
        kids = [folder(100 + i, f"F{i}") for i in range(10)]
        routes = {"parent_id=-1": [listing(*kids)]}
        for i in range(10):
            routes[f"parent_id={100 + i}"] = [_Resp(503, None)] * 6 + [
                listing(video(200 + i, f"V{i}", f"https://cdn/{i}.m3u8"))]
        sess = FakeSession(routes)
        lines, st = self._walk(sess, concurrency=4)
        self.assertEqual([l.split(":")[0] for l in lines], [f"V{i}" for i in range(10)])
        self.assertEqual(st["folders_failed"], 0)

    def test_notes_pdf_follows_its_own_video_across_folders(self):
        def lec(i, t):
            return {"id": i, "Title": t, "material_type": "VIDEO", "download_link": f"E(https://cdn/{i}.m3u8)",
                    "pdf_link": f"E(https://cdn/{i}.pdf)", "pdf_encryption_key": "E(abcdefg)"}
        sess = FakeSession({
            "parent_id=-1": [listing(folder(1, "Eng"), folder(2, "Legal"))],
            "parent_id=1": [listing(lec(10, "E1"), lec(11, "E2"))],
            "parent_id=2": [listing(lec(20, "L1"))],
        })
        lines, _ = self._walk(sess)
        self.assertEqual(lines, [
            "E1:https://cdn/10.m3u8", "E1:https://cdn/10.pdf",
            "E2:https://cdn/11.m3u8", "E2:https://cdn/11.pdf",
            "L1:https://cdn/20.m3u8", "L1:https://cdn/20.pdf",
        ])


if __name__ == "__main__":
    unittest.main()
