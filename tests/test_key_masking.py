"""No part of a user-supplied DRM/HLS key may reach screen, logs, captions or
file names. The key stays only in the TXT line and in the actual decrypt call.

mask_key (uploader/utils.py) replaces any KID:KEY pair or bare >=16-hex key with
"🔑 key hidden" — no partial key, not even the first characters. These tests run
the REAL mask_key body (AST-extracted so utils' pyrogram/vars imports aren't
needed) and statically confirm every leak site is wrapped.
"""
import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS_SRC = open(os.path.join(ROOT, "uploader", "utils.py"), encoding="utf-8").read()
SAINI = open(os.path.join(ROOT, "uploader", "saini.py"), encoding="utf-8").read()
DRM = open(os.path.join(ROOT, "uploader", "drm_handler.py"), encoding="utf-8").read()

KID = "7e1e3f2a9b4c5d6e8f0a1b2c3d4e5f60"
KEY = "00112233445566778899aabbccddeeff"
INLINE = "0123456789abcdef0123456789abcdef"  # 32-hex inline *key


def _extract_mask_key():
    """Exec only the _KEY_MATERIAL regex + mask_key (no pyrogram/vars needed)."""
    tree = ast.parse(UTILS_SRC)
    ns = {"re": re}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            getattr(t, "id", "") == "_KEY_MATERIAL" for t in node.targets
        ):
            exec(ast.get_source_segment(UTILS_SRC, node), ns)
        if isinstance(node, ast.FunctionDef) and node.name == "mask_key":
            exec(ast.get_source_segment(UTILS_SRC, node), ns)
    assert "mask_key" in ns and "_KEY_MATERIAL" in ns, "mask_key/_KEY_MATERIAL not found"
    return ns["mask_key"]


mask_key = _extract_mask_key()


def _has_long_hex(s):
    return bool(re.search(r"[0-9a-fA-F]{16,}", s))


class MaskBehaviour(unittest.TestCase):
    def test_kid_key_pair_fully_hidden(self):
        out = mask_key(f'mp4decrypt --key {KID}:{KEY} "v.mp4" "d.mp4"')
        self.assertNotIn(KID, out)
        self.assertNotIn(KEY, out)
        self.assertNotIn(KID[:4], out)          # not even the first 4 chars
        self.assertIn("🔑 key hidden", out)
        self.assertFalse(_has_long_hex(out))

    def test_bare_inline_32hex_hidden(self):
        out = mask_key(f"url*{INLINE}")
        self.assertNotIn(INLINE, out)
        self.assertNotIn(INLINE[:4], out)
        self.assertFalse(_has_long_hex(out))

    def test_keys_string_hidden(self):
        out = mask_key(f"--key {KID}:{KEY} --key {KEY}:{KID}")
        self.assertFalse(_has_long_hex(out))
        for frag in (KID, KEY, KID[:6], KEY[:6]):
            self.assertNotIn(frag, out)

    def test_normal_text_untouched(self):
        for s in ("normal title no key", "Capsule #10 AK", "ffmpeg -y -i a.mp4"):
            self.assertEqual(mask_key(s), s)

    def test_empty_and_none_safe(self):
        self.assertEqual(mask_key(""), "")
        self.assertIsNone(mask_key(None))

    def test_exception_object_masked(self):
        out = mask_key(Exception(f"boom --key {KID}:{KEY}"))
        self.assertFalse(_has_long_hex(out))
        self.assertNotIn(KID, out)


class SainiWiring(unittest.TestCase):
    def test_imports_mask_key(self):
        self.assertIn("mask_key", SAINI)
        self.assertRegex(SAINI, r"from utils import .*mask_key")

    def test_keys_line_prints_no_value(self):
        # the "Keys:" status must not interpolate keys_string at all
        self.assertIn('print("🔑 Keys: hidden")', SAINI)
        self.assertNotIn('print(f"🔑 Keys: {keys_string}")', SAINI)

    def test_decrypt_command_prints_masked(self):
        self.assertIn('print(f"🔓 Decrypting Video: {mask_key(cmd_v)}")', SAINI)
        self.assertIn('print(f"🔓 Decrypting Audio: {mask_key(cmd_a)}")', SAINI)
        # raw command prints must be gone
        self.assertNotIn('print(f"🔓 Decrypting Video: {cmd_v}")', SAINI)
        self.assertNotIn('print(f"🔓 Decrypting Audio: {cmd_a}")', SAINI)

    def test_errors_and_download_cmd_masked(self):
        for frag in (
            'print(f"❌ mp4decrypt (Video) Failed: {mask_key(err_v or out_v)}")',
            'print(f"❌ Download Failed: {mask_key(err)}")',
            'print(f"❌ FFmpeg Merge Failed: {mask_key(err_m)}")',
            "print(mask_key(download_cmd))",
            "logging.info(mask_key(download_cmd))",
        ):
            self.assertIn(frag, SAINI)

    def test_actual_decrypt_call_unchanged(self):
        # the command built for the shell still carries the real keys_string
        self.assertIn('cmd_v = f\'mp4decrypt {keys_string} "{video_file}" "{decrypted_video}"\'', SAINI)
        self.assertIn("rc_v, out_v, err_v = await _run_shell_capture(cmd_v)", SAINI)


class DrmWiring(unittest.TestCase):
    def test_dragoapi_key_masked(self):
        self.assertIn("appxkey={mask_key(appxkey)}", DRM)
        self.assertNotIn("appxkey={appxkey}", DRM)

    def test_inline_key_stripped_from_title(self):
        self.assertIn(r"re.sub(r'\*[0-9a-fA-F]{32}\b', '', links[i][0])", DRM)


if __name__ == "__main__":
    unittest.main()
