"""Inline TXT-line AES key for Origin/encrypted HLS (fake data, no network).

Covers:
- parse_inline_hls_key: strips `*<32hex>` only from plain .m3u8 lines, leaves
  appx/encrypted/dragoapi links and bad keys alone
- hls_decrypt_with_key: decrypts AES-128-CBC segments with the user-supplied key,
  using the playlist IV and the media-sequence IV fallback
"""
import os
import sys
import unittest

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "uploader"))

import hls_keyline  # noqa: E402


class ParseInlineKeyTests(unittest.TestCase):
    def test_plain_m3u8_with_key(self):
        key = "ab" * 16
        url, k = hls_keyline.parse_inline_hls_key(f"https://cdn.origin.in/video/master.m3u8*{key}")
        self.assertEqual(url, "https://cdn.origin.in/video/master.m3u8")
        self.assertEqual(k, key)

    def test_no_key(self):
        url, k = hls_keyline.parse_inline_hls_key("https://cdn.origin.in/video/master.m3u8")
        self.assertEqual(url, "https://cdn.origin.in/video/master.m3u8")
        self.assertIsNone(k)

    def test_bad_key_length_ignored(self):
        # Not a 32-hex key -> leave the line untouched (don't strip the *).
        url, k = hls_keyline.parse_inline_hls_key("https://x/master.m3u8*abcd")
        self.assertIsNone(k)
        self.assertEqual(url, "https://x/master.m3u8*abcd")

    def test_appx_and_encrypted_left_alone(self):
        enc = "https://encrypted.m3u8.example/v.m3u8*" + "cc" * 16
        url, k = hls_keyline.parse_inline_hls_key(enc)
        self.assertIsNone(k)  # encrypted.m carries its own *key handling
        self.assertEqual(url, enc)
        appx = "https://appx-api.example/v.m3u8*" + "dd" * 16
        self.assertIsNone(hls_keyline.parse_inline_hls_key(appx)[1])

    def test_non_m3u8_left_alone(self):
        u = "https://x/file.mkv*" + "ee" * 16
        self.assertEqual(hls_keyline.parse_inline_hls_key(u), (u, None))


def _valid_ts(n=0):
    seg = bytearray(377)
    seg[0] = 0x47
    seg[188] = 0x47
    seg[376] = 0x47
    seg[1] = n & 0xFF
    return bytes(seg)


class HlsDecryptWithKeyTests(unittest.TestCase):
    def test_decrypt_with_playlist_iv(self):
        key = bytes.fromhex("aa" * 16)
        iv = bytes.fromhex("bb" * 16)
        p0, p1 = _valid_ts(0), _valid_ts(1)
        enc0 = AES.new(key, AES.MODE_CBC, iv).encrypt(pad(p0, 16))
        enc1 = AES.new(key, AES.MODE_CBC, iv).encrypt(pad(p1, 16))
        playlist = (
            "#EXTM3U\n"
            f'#EXT-X-KEY:METHOD=AES-128,URI="k.bin",IV=0x{iv.hex()}\n'
            "seg0.ts\nseg1.ts\n#EXT-X-ENDLIST\n"
        )
        store = {"http://x/seg0.ts": enc0, "http://x/seg1.ts": enc1}
        out = hls_keyline.hls_decrypt_with_key(playlist, "http://x/index.m3u8", "aa" * 16,
                                               lambda u: store.get(u, b""))
        self.assertEqual(out, p0 + p1)

    def test_decrypt_with_media_sequence_iv(self):
        # No IV in playlist -> IV is the media-sequence number per segment.
        key = bytes.fromhex("12" * 16)
        seq = 7
        p0, p1 = _valid_ts(0), _valid_ts(1)
        enc0 = AES.new(key, AES.MODE_CBC, (seq + 0).to_bytes(16, "big")).encrypt(pad(p0, 16))
        enc1 = AES.new(key, AES.MODE_CBC, (seq + 1).to_bytes(16, "big")).encrypt(pad(p1, 16))
        playlist = (
            "#EXTM3U\n"
            f"#EXT-X-MEDIA-SEQUENCE:{seq}\n"
            '#EXT-X-KEY:METHOD=AES-128,URI="k.bin"\n'
            "seg0.ts\nseg1.ts\n#EXT-X-ENDLIST\n"
        )
        store = {"http://x/seg0.ts": enc0, "http://x/seg1.ts": enc1}
        out = hls_keyline.hls_decrypt_with_key(playlist, "http://x/index.m3u8", "12" * 16,
                                               lambda u: store.get(u, b""))
        self.assertEqual(out, p0 + p1)


if __name__ == "__main__":
    unittest.main()
