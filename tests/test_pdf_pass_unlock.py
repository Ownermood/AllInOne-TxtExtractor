"""Upload-side PDF unlock using the user's own [Pass: ...] from the TXT line.

The Origin login extractor writes the real open-password into each PDF's title as
"[Pass: <value>]". On upload the bot opens the PDF with exactly that password and uploads
an unlocked copy (no password needed to open), and strips "[Pass: ...]" from the title/name.
On a missing/wrong password it uploads the original and says so. Nothing guesses or cracks.

Behavioural tests run the REAL unlock_pdf_file body (AST-extracted so origin_media_tools'
heavy imports aren't needed) against a generated password-protected PDF.
Static tests confirm drm_handler parses/strips [Pass:] and unlocks in the PDF branch.
"""
import ast
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "uploader"))

from pypdf import PdfReader, PdfWriter  # noqa: E402

DRM = open(os.path.join(ROOT, "uploader", "drm_handler.py"), encoding="utf-8").read()
OMT_SRC = open(os.path.join(ROOT, "uploader", "origin_media_tools.py"), encoding="utf-8").read()


def _extract_unlock():
    """Exec only unlock_pdf_file with light stubs (no yt_dlp)."""
    tree = ast.parse(OMT_SRC)
    ns = {
        "os": os,
        "tempfile": tempfile,
        "PdfReader": PdfReader,
        "PdfWriter": PdfWriter,
        "MAX_PDF_BYTES": 100 * 1024 * 1024,
    }
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "unlock_pdf_file":
            exec(ast.get_source_segment(OMT_SRC, node), ns)
            return ns["unlock_pdf_file"]
    raise AssertionError("unlock_pdf_file not found")


unlock_pdf_file = _extract_unlock()
PASSWORD = "2c746ea8-d7d1-47ad-b8af-7cb1317d8a8c"


def _make_locked_pdf(path, password=PASSWORD, pages=2):
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=200, height=200)
    if password is not None:
        w.encrypt(password)
    with open(path, "wb") as f:
        w.write(f)


class UnlockBehaviour(unittest.TestCase):
    def test_right_password_produces_unlocked_copy(self):
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "in.pdf")
            out = os.path.join(td, "out.pdf")
            _make_locked_pdf(src, PASSWORD, pages=3)
            self.assertTrue(PdfReader(src).is_encrypted)
            unlock_pdf_file(src, PASSWORD, out)
            r = PdfReader(out)
            self.assertFalse(r.is_encrypted)          # opens with no password
            self.assertEqual(len(r.pages), 3)          # all pages preserved

    def test_wrong_password_raises(self):
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "in.pdf")
            out = os.path.join(td, "out.pdf")
            _make_locked_pdf(src, PASSWORD)
            with self.assertRaises(Exception):
                unlock_pdf_file(src, "wrong-password", out)
            self.assertFalse(os.path.exists(out))      # no broken copy left

    def test_no_password_on_plain_pdf_still_copies(self):
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "in.pdf")
            out = os.path.join(td, "out.pdf")
            _make_locked_pdf(src, password=None, pages=2)  # not encrypted
            self.assertFalse(PdfReader(src).is_encrypted)
            unlock_pdf_file(src, "", out)
            r = PdfReader(out)
            self.assertFalse(r.is_encrypted)
            self.assertEqual(len(r.pages), 2)


class PassParsingRegex(unittest.TestCase):
    """The exact regex drm_handler uses must pull the password and strip the marker."""

    PARSE = re.compile(r'\[Pass:\s*([^\]]+?)\s*\]')
    STRIP = re.compile(r'\s*\[Pass:\s*[^\]]*\]')

    def test_extracts_password_from_title(self):
        title = f"(General Lectures) GKCA Marathon Notes [Pass: {PASSWORD}]: https"
        m = self.PARSE.search(title)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1).strip(), PASSWORD)

    def test_strips_marker_from_title(self):
        title = f"GKCA Marathon Notes [Pass: {PASSWORD}]"
        cleaned = self.STRIP.sub("", title).strip()
        self.assertEqual(cleaned, "GKCA Marathon Notes")
        self.assertNotIn("Pass", cleaned)

    def test_title_without_pass_untouched(self):
        title = "Capsule #10 AK"
        self.assertIsNone(self.PARSE.search(title))
        self.assertEqual(self.STRIP.sub("", title).strip(), title)


class DrmHandlerWiring(unittest.TestCase):
    def test_parses_and_strips_pass_before_name_mangling(self):
        self.assertIn(r"re.search(r'\[Pass:\s*([^\]]+?)\s*\]', links[i][0])", DRM)
        self.assertIn("_pdf_pass = _mpass.group(1).strip()", DRM)
        self.assertIn(r"links[i][0] = re.sub(r'\s*\[Pass:\s*[^\]]*\]', '', links[i][0]).strip()", DRM)
        # strip happens before name1 is built (so file name + caption are clean)
        self.assertLess(DRM.index("_pdf_pass = _mpass.group(1)"), DRM.index("name1 = links[i][0].replace("))

    def test_unlocks_with_own_password_in_pdf_branch(self):
        self.assertIn("from origin_media_tools import unlock_pdf_file as _unlock_pdf", DRM)
        self.assertIn("await asyncio.to_thread(_unlock_pdf, pdf_dest, _pdf_pass, _unl)", DRM)
        self.assertIn("os.replace(_unl, pdf_dest)", DRM)
        # unlock runs only when a password was parsed
        self.assertIn("if _pdf_pass:", DRM)
        # fallback note on failure, original still uploaded
        self.assertIn("PDF LOCKED", DRM)
        # unlock happens before the file is staged for upload
        self.assertLess(DRM.index("os.replace(_unl, pdf_dest)"),
                        DRM.index("_up_dir, pdf_dest = _stage_for_upload(pdf_dest, count)"))

    def test_no_bruteforce_or_recovery(self):
        # only the exact supplied password is used; no guessing machinery.
        # strip comments so words in explanatory comments ("nothing brute-forces
        # or recovers a password") don't trip the check — we test real code.
        code = "\n".join(
            line.split("#", 1)[0] for line in DRM.splitlines()
        )
        for bad in ("itertools", "brute", "wordlist", "crack", "pikepdf.open(", "recover"):
            self.assertNotIn(bad, code)


if __name__ == "__main__":
    unittest.main()
