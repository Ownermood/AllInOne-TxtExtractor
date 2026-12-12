"""Detection-only DRM check for DASH .mpd manifests (no key extraction).

_mpd_looks_drm is read straight from uploader/drm_handler.py so the bot's
Telegram libraries are not needed. A fake requests object feeds manifest
bodies; the function must only READ them and never attempt any key work.
"""
import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_FIXTURES = {}  # url -> (status_code, body)


class _FakeResp:
    def __init__(self, status_code, text):
        self.status_code = status_code
        self.text = text


class _FakeRequests:
    def get(self, url, timeout=None, headers=None):
        if url.endswith("raise.mpd"):
            raise RuntimeError("network down")
        status, body = _FIXTURES.get(url, (404, ""))
        return _FakeResp(status, body)


def _load():
    path = os.path.join(ROOT, "uploader", "drm_handler.py")
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    seg = None
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name == "_mpd_looks_drm":
            seg = ast.get_source_segment(src, n)
    assert seg, "_mpd_looks_drm not found in drm_handler.py"
    ns = {"requests": _FakeRequests()}
    exec(seg, ns)
    return ns["_mpd_looks_drm"]


_mpd_looks_drm = _load()

WIDEVINE_MPD = (
    '<?xml version="1.0"?>\n<MPD><Period><AdaptationSet>\n'
    '<ContentProtection schemeIdUri="urn:mpeg:dash:mp4protection:2011" value="cenc"/>\n'
    '<ContentProtection schemeIdUri="urn:uuid:EDEF8BA9-79D6-4ACE-A3C8-27DCD51D21ED">\n'
    '<cenc:pssh>AAAAW3Bzc2g=</cenc:pssh></ContentProtection>\n'
    '</AdaptationSet></Period></MPD>'
)

CLEAR_MPD = (
    '<?xml version="1.0"?>\n<MPD><Period><AdaptationSet>\n'
    '<Representation id="1" bandwidth="800000"/>\n'
    '</AdaptationSet></Period></MPD>'
)


class MpdDrmDetectionTests(unittest.TestCase):
    def setUp(self):
        _FIXTURES.clear()

    def test_widevine_manifest_is_drm(self):
        _FIXTURES["https://cf/master.mpd"] = (200, WIDEVINE_MPD)
        self.assertTrue(_mpd_looks_drm("https://cf/master.mpd"))

    def test_clear_manifest_not_drm(self):
        _FIXTURES["https://cf/clear.mpd"] = (200, CLEAR_MPD)
        self.assertFalse(_mpd_looks_drm("https://cf/clear.mpd"))

    def test_non_mpd_url_not_drm(self):
        self.assertFalse(_mpd_looks_drm("https://cf/video.mp4"))

    def test_non_200_not_drm(self):
        _FIXTURES["https://cf/down.mpd"] = (403, WIDEVINE_MPD)
        self.assertFalse(_mpd_looks_drm("https://cf/down.mpd"))

    def test_network_error_not_drm(self):
        self.assertFalse(_mpd_looks_drm("https://cf/raise.mpd"))

    def test_empty_body_not_drm(self):
        _FIXTURES["https://cf/empty.mpd"] = (200, "")
        self.assertFalse(_mpd_looks_drm("https://cf/empty.mpd"))


class DownloadVideoDashRoutingTest(unittest.TestCase):
    """DASH .mpd must use yt-dlp's native fragment downloader, not aria2c."""

    def test_mpd_disables_aria2c(self):
        src = open(os.path.join(ROOT, "uploader", "saini.py"), encoding="utf-8").read()
        self.assertIn("is_dash", src)
        self.assertIn("(not is_dash)", src)


if __name__ == "__main__":
    unittest.main()
