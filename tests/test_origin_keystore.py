"""Origin saved plain-key store + its use during decryption (fake data, no network).

Covers:
- keystore CRUD on the local-file backend (Mongo forced off)
- bulk import_text parsing (videoId:hexkey / kid=key / comments / dupes / bad lines)
- a saved plain key is offered as the FIRST decryption candidate, unchanged
  (never unwrapped)
- _decrypt_m3u8 succeeds with a saved key and raises UnsupportedStreamError
  (clean skip) when the portal key is unsupported and no key is saved
"""
import importlib
import os
import sys
import tempfile
import unittest

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "uploader"))

import origin_keystore  # noqa: E402
from origin_client import OriginClient, UnsupportedStreamError  # noqa: E402


class KeystoreCrudTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self._tmp.close()
        os.unlink(self._tmp.name)
        origin_keystore._LOCAL_PATH = self._tmp.name
        # Force the local-file backend so the test never touches Mongo.
        self._orig_coll = origin_keystore._mongo_coll
        origin_keystore._mongo_coll = lambda: None

    def tearDown(self):
        origin_keystore._mongo_coll = self._orig_coll
        try:
            os.unlink(self._tmp.name)
        except OSError:
            pass

    def test_set_get_roundtrip(self):
        vid = "AABBCCDDEEFF001122334455"  # 24-hex video id
        key = "0123456789abcdef0123456789abcdef"  # 32-hex plain key
        self.assertTrue(origin_keystore.set_key(vid, key))
        got = origin_keystore.get_key(vid)
        self.assertEqual(got, bytes.fromhex(key))
        # case-insensitive video id lookup
        self.assertEqual(origin_keystore.get_key(vid.lower()), bytes.fromhex(key))
        self.assertEqual(origin_keystore.count(), 1)

    def test_reject_bad_key(self):
        self.assertFalse(origin_keystore.set_key("vid1", "not-hex"))
        self.assertFalse(origin_keystore.set_key("vid1", "abcd"))  # too short
        self.assertIsNone(origin_keystore.get_key("vid1"))

    def test_remove_and_list(self):
        origin_keystore.set_key("v1", "a" * 32)
        origin_keystore.set_key("v2", "b" * 32)
        self.assertEqual(set(origin_keystore.list_keys()), {"v1", "v2"})
        self.assertTrue(origin_keystore.remove_key("v1"))
        self.assertFalse(origin_keystore.remove_key("v1"))
        self.assertEqual(set(origin_keystore.list_keys()), {"v2"})

    def test_import_text(self):
        text = (
            "# comment line\n"
            "\n"
            "vidA:" + "a" * 32 + "\n"
            "vidB = " + "b" * 32 + "\n"      # = separator + spaces
            "vidC," + "c" * 32 + "\n"        # comma separator
            "vidA:" + "d" * 32 + "\n"        # duplicate in file -> skipped
            "badline-no-key\n"              # bad -> skipped
            "vidD:zzzz\n"                   # bad key -> skipped
        )
        res = origin_keystore.import_text(text)
        self.assertEqual(res["added"], 3)      # A, B, C
        self.assertEqual(res["skipped"], 3)     # dup A, badline, bad vidD
        self.assertEqual(origin_keystore.get_key("vidA"), bytes.fromhex("a" * 32))
        self.assertEqual(origin_keystore.get_key("vidb"), bytes.fromhex("b" * 32))

    def test_import_updates_existing(self):
        origin_keystore.set_key("vidX", "a" * 32)
        res = origin_keystore.import_text("vidX:" + "e" * 32 + "\n")
        self.assertEqual(res["updated"], 1)
        self.assertEqual(origin_keystore.get_key("vidX"), bytes.fromhex("e" * 32))


class CandidateOrderingTests(unittest.TestCase):
    def test_saved_key_is_first_and_unchanged(self):
        apk = b"\x00" * 16
        saved = bytes.fromhex("11" * 16)
        wrapped = bytes(range(64))  # unsupported 64-byte portal key
        cands = OriginClient._candidate_keys_from_bytes(apk, wrapped, [saved])
        self.assertTrue(cands)
        self.assertEqual(cands[0], saved)  # saved key tried first, exactly as given

    def test_saved_key_when_portal_key_empty(self):
        saved = bytes.fromhex("22" * 16)
        cands = OriginClient._candidate_keys_from_bytes(b"\x00" * 16, b"", [saved])
        self.assertEqual(cands, [saved])

    def test_non_16byte_extra_ignored(self):
        cands = OriginClient._candidate_keys_from_bytes(b"\x00" * 16, b"", [b"short"])
        self.assertEqual(cands, [])


def _make_client():
    oc = OriginClient.__new__(OriginClient)
    oc._dl_diag = {}
    return oc


def _valid_ts_segment() -> bytes:
    seg = bytearray(377)
    seg[0] = 0x47
    seg[188] = 0x47
    seg[376] = 0x47
    return bytes(seg)


class DecryptWithSavedKeyTests(unittest.TestCase):
    def setUp(self):
        self.key = bytes.fromhex("aa" * 16)
        self.iv = bytes.fromhex("bb" * 16)
        plain = _valid_ts_segment()
        self.enc_seg = AES.new(self.key, AES.MODE_CBC, self.iv).encrypt(pad(plain, 16))
        self.m3u8 = (
            "#EXTM3U\n"
            f'#EXT-X-KEY:METHOD=AES-128,URI="key.bin",IV=0x{self.iv.hex()}\n'
            "seg0.ts\n"
            "#EXT-X-ENDLIST\n"
        ).encode()
        self.wrapped = bytes(range(64))  # portal key the bot can't use

    def _fetch(self, url, retries=4, timeout=25):
        if url.endswith("index.m3u8"):
            return self.m3u8
        if url.endswith("key.bin"):
            return self.wrapped
        if url.endswith("seg0.ts"):
            return self.enc_seg
        raise RuntimeError(f"unexpected url {url}")

    def test_decrypts_with_saved_key(self):
        oc = _make_client()
        oc.fetch_bytes = self._fetch
        out = tempfile.NamedTemporaryFile(suffix=".ts", delete=False)
        out.close()
        try:
            ok = oc._decrypt_m3u8(
                b"\x00" * 16, "http://x/index.m3u8", out.name,
                None, 2, None, [self.key],
            )
            self.assertTrue(ok)
            with open(out.name, "rb") as f:
                data = f.read()
            self.assertTrue(OriginClient._is_valid_media_segment(data))
        finally:
            os.unlink(out.name)

    def test_missing_key_raises_unsupported(self):
        oc = _make_client()
        oc.fetch_bytes = self._fetch
        out = tempfile.NamedTemporaryFile(suffix=".ts", delete=False)
        out.close()
        try:
            with self.assertRaises(UnsupportedStreamError):
                oc._decrypt_m3u8(
                    b"\x00" * 16, "http://x/index.m3u8", out.name,
                    None, 2, None, None,
                )
        finally:
            os.unlink(out.name)


class MissingKeyStoreTests(unittest.TestCase):
    """Persisted key-missing lecture records survive a restart (local backend)."""

    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self._tmp.close()
        os.unlink(self._tmp.name)
        origin_keystore._MISSING_LOCAL_PATH = self._tmp.name
        self._orig_coll = origin_keystore._missing_coll
        origin_keystore._missing_coll = lambda: None

    def tearDown(self):
        origin_keystore._missing_coll = self._orig_coll
        try:
            os.unlink(self._tmp.name)
        except OSError:
            pass

    def test_add_list_pop(self):
        lec = {"title": "RC & CR Marathon", "id": "abc"}
        self.assertTrue(origin_keystore.add_missing(
            101, "6A8A754779C72E75DD9BE079", "RC & CR Marathon", "Sec1", lec,
            batch_name="CLAT27", upload_chat=-1001,
        ))
        got = origin_keystore.list_missing(101)
        self.assertEqual(len(got), 1)
        rec = got[0]
        self.assertEqual(rec["vid"], "6a8a754779c72e75dd9be079")  # normalised
        self.assertEqual(rec["lec"], lec)
        self.assertEqual(rec["batch_name"], "CLAT27")
        self.assertEqual(rec["upload_chat"], -1001)
        # other users isolated
        self.assertEqual(origin_keystore.list_missing(999), [])
        # pop clears it
        self.assertTrue(origin_keystore.pop_missing(101, "6a8a754779c72e75dd9be079"))
        self.assertEqual(origin_keystore.list_missing(101), [])
        self.assertFalse(origin_keystore.pop_missing(101, "6a8a754779c72e75dd9be079"))

    def test_upsert_same_vid(self):
        origin_keystore.add_missing(5, "vidZ", "old", "s", {"n": 1})
        origin_keystore.add_missing(5, "vidZ", "new", "s", {"n": 2})
        got = origin_keystore.list_missing(5)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["title"], "new")
        self.assertEqual(got[0]["lec"], {"n": 2})

    def test_order_latest_last(self):
        origin_keystore.add_missing(7, "v1", "first", "s", {})
        origin_keystore.add_missing(7, "v2", "second", "s", {})
        got = origin_keystore.list_missing(7)
        self.assertEqual([r["vid"] for r in got], ["v1", "v2"])

    def test_survives_restart(self):
        lec = {"title": "Locked Lecture", "playlist": "x.m3u8"}
        origin_keystore.add_missing(
            42, "DEADBEEFDEADBEEF", "Locked Lecture", "Section A", lec,
            batch_name="Batch1", upload_chat=-100500,
        )
        # Simulate a bot restart: reload the module from scratch, pointing it at
        # the same on-disk file via the env var, with Mongo still forced off.
        os.environ["ORIGIN_MISSING_FILE"] = self._tmp.name
        try:
            reloaded = importlib.reload(origin_keystore)
            reloaded._missing_coll = lambda: None
            got = reloaded.list_missing(42)
            self.assertEqual(len(got), 1)
            self.assertEqual(got[0]["vid"], "deadbeefdeadbeef")
            self.assertEqual(got[0]["lec"], lec)
            self.assertEqual(got[0]["batch_name"], "Batch1")
            self.assertEqual(got[0]["upload_chat"], -100500)
        finally:
            os.environ.pop("ORIGIN_MISSING_FILE", None)
            importlib.reload(origin_keystore)  # restore default module state


if __name__ == "__main__":
    unittest.main()
