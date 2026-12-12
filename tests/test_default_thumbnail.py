"""Default brand (CLAT OWNER) thumbnail on document uploads.

topic_handler.send_document_with_fallback should attach the brand thumbnail
when the caller passes none, let set_doc_thumb() point at the user's own
thumbnail (which then overrides the brand default), and never override a thumb
the caller passed explicitly. aiohttp/vars are stubbed so no network or config
is touched. Also checks the repo ships a valid Telegram thumbnail asset and
that drm_handler wires the brand thumb for videos + documents.
"""
import asyncio
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSET = os.path.join(ROOT, "assets", "clat_owner_thumb.jpg")
DRM = open(os.path.join(ROOT, "uploader", "drm_handler.py"), encoding="utf-8").read()


def _load_topic_handler():
    saved = dict(sys.modules)
    sys.modules["aiohttp"] = types.ModuleType("aiohttp")
    sys.modules["vars"] = types.SimpleNamespace(BOT_TOKEN="x")
    sys.path.insert(0, os.path.join(ROOT, "uploader"))
    sys.modules.pop("topic_handler", None)
    import topic_handler
    return topic_handler, saved


class _Bot:
    def __init__(self):
        self.kw = None

    async def send_document(self, chat_id, **kwargs):
        self.kw = kwargs
        return types.SimpleNamespace(id=1)


class DefaultThumbnailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.TH, cls.saved = _load_topic_handler()

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(os.path.join(ROOT, "uploader"))
        for k in list(sys.modules):
            if k not in cls.saved:
                del sys.modules[k]
        sys.modules.update(cls.saved)

    def setUp(self):
        self.TH.set_doc_thumb(None)  # start from the brand default each test

    def _send(self, **kwargs):
        bot = _Bot()
        asyncio.run(self.TH.send_document_with_fallback(bot, 123, "f.pdf", "cap", None, **kwargs))
        return bot.kw

    def test_asset_is_valid_telegram_thumb(self):
        self.assertTrue(os.path.isfile(ASSET))
        self.assertLess(os.path.getsize(ASSET), 200 * 1024)  # Telegram thumb < 200 KB
        from PIL import Image
        im = Image.open(ASSET)
        self.assertEqual(im.format, "JPEG")
        self.assertLessEqual(max(im.size), 320)  # max side <= 320

    def test_brand_default_applied_when_no_thumb(self):
        kw = self._send()
        self.assertEqual(kw.get("thumb"), self.TH.BRAND_THUMB)

    def test_custom_thumb_overrides_brand(self):
        self.TH.set_doc_thumb(ASSET)  # any existing file stands in for the user's own thumb
        kw = self._send()
        self.assertEqual(kw.get("thumb"), ASSET)

    def test_set_doc_thumb_ignores_missing_or_auto(self):
        self.TH.set_doc_thumb("/d")
        self.assertEqual(self._send().get("thumb"), self.TH.BRAND_THUMB)
        self.TH.set_doc_thumb("/no/such/file.jpg")
        self.assertEqual(self._send().get("thumb"), self.TH.BRAND_THUMB)

    def test_explicit_caller_thumb_not_overridden(self):
        kw = self._send(thumb="/tmp/caller.jpg")
        self.assertEqual(kw.get("thumb"), "/tmp/caller.jpg")

    def test_drm_handler_wires_brand_thumb(self):
        # video default: brand thumb replaces the auto frame when no custom one is set
        self.assertIn('if thumb == "/d" and os.path.isfile(BRAND_THUMB):', DRM)
        self.assertIn("thumb = BRAND_THUMB", DRM)
        # document default driven by the same resolved thumb
        self.assertIn("set_doc_thumb(thumb)", DRM)
        # the imported-TXT archive send carries the brand thumb too
        self.assertIn('{"thumb": BRAND_THUMB} if os.path.isfile(BRAND_THUMB) else {}', DRM)


if __name__ == "__main__":
    unittest.main()
