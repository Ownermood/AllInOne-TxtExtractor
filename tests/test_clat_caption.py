"""Default (/cc0) caption branding.

_clat_caption is read straight from uploader/drm_handler.py so the bot's
Telegram libraries are not needed. It must:
  * brand "Extracted By" as CLAT OWNER when no custom Credit is set
    (i.e. the credit is still the untouched config default), and
  * honour a user-set Credit (Settings > Add Credit) when it differs
    from that default.
This covers the /cc0 caption used for video AND PDF/zip/img/html uploads.
"""
import ast
import html as _html
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The untouched config default (what vars.CREDIT / globals.CR start as).
DEFAULT_CREDIT = "All-in-One Bot"
DEFAULT_LINK = "https://t.me/YourChannel"


class _Globals:
    CR = DEFAULT_CREDIT
    CR_LINK = DEFAULT_LINK


def _load(globals_obj):
    path = os.path.join(ROOT, "uploader", "drm_handler.py")
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    seg = None
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name == "_clat_caption":
            seg = ast.get_source_segment(src, n)
    assert seg, "_clat_caption not found in drm_handler.py"
    ns = {
        "globals": globals_obj,
        "CREDIT": DEFAULT_CREDIT,
        "CREDIT_LINK": DEFAULT_LINK,
        "_html": _html,
    }
    exec(seg, ns)
    return ns["_clat_caption"]


class ClatCaptionBrandingTests(unittest.TestCase):
    def test_untouched_default_shows_clat_owner(self):
        g = _Globals()
        g.CR = DEFAULT_CREDIT
        g.CR_LINK = DEFAULT_LINK
        cap = _load(g)(1, "Lecture 1", "Topic A", "Batch X")
        self.assertIn("CLAT OWNER", cap)
        self.assertIn("https://t.me/CLAT_OWNER", cap)
        self.assertNotIn("All-in-One Bot", cap)

    def test_empty_credit_shows_clat_owner(self):
        g = _Globals()
        g.CR = ""
        g.CR_LINK = ""
        cap = _load(g)(1, "L", "T", "B")
        self.assertIn("CLAT OWNER", cap)
        self.assertIn("https://t.me/CLAT_OWNER", cap)

    def test_user_set_credit_name_and_link_honoured(self):
        g = _Globals()
        g.CR = "My Channel"
        g.CR_LINK = "https://t.me/mychannel"
        cap = _load(g)(1, "L", "T", "B")
        self.assertIn("My Channel", cap)
        self.assertIn("https://t.me/mychannel", cap)
        self.assertNotIn("CLAT OWNER", cap)

    def test_user_set_name_only_keeps_clat_link(self):
        # Name changed but link still the default -> name honoured, CLAT link kept.
        g = _Globals()
        g.CR = "My Channel"
        g.CR_LINK = DEFAULT_LINK
        cap = _load(g)(1, "L", "T", "B")
        self.assertIn("My Channel", cap)
        self.assertIn("https://t.me/CLAT_OWNER", cap)

    def test_caption_structure_preserved(self):
        g = _Globals()
        cap = _load(g)(7, "Title Here", "Topic A", "Batch X")
        self.assertIn("<b>Index:</b> 007", cap)
        self.assertIn("<b>Title:</b> Title Here", cap)
        self.assertIn("<b>Topic:</b> Topic A", cap)
        self.assertIn("<b>Batch:</b> Batch X", cap)
        self.assertIn("<b>Extracted By:</b>", cap)

    def test_default_caption_feeds_all_file_types(self):
        # /cc0 assigns _clat_caption to video, zip, img, html and message captions.
        src = open(os.path.join(ROOT, "uploader", "drm_handler.py"), encoding="utf-8").read()
        self.assertIn('cc = cc1 = cczip = ccimg = ccm = cchtml = _clat_caption', src)


if __name__ == "__main__":
    unittest.main()
