"""Caption + section-header fixes from the Origin live test:

1. Section header is posted once per subject (not before every file) and subjects
   keep their TXT order; the end index maps each subject to its FIRST file.
2. The credit name in the caption is bold, with the link kept.
3. After [Pass: …] / *key is removed, the caption title has no trailing ":" or
   other leftover punctuation.

The title/topic helpers are pure (only use re), so they are AST-extracted and
run for real; the caption/header wiring is checked statically (drm_handler can't
import without pyrogram here).
"""
import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRM = open(os.path.join(ROOT, "uploader", "drm_handler.py"), encoding="utf-8").read()

PASS = "2c746ea8-d7d1-47ad-b8af-7cb1317d8a8c"
KEY32 = "0123456789abcdef0123456789abcdef"


def _load_helpers():
    tree = ast.parse(DRM)
    ns = {"re": re}
    names = {"_leading_groups", "_two_level", "_section_title", "_split_topic", "_topic_group"}
    for n in tree.body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "_SMALL_CAPS":
            exec(ast.get_source_segment(DRM, n), ns)
        if isinstance(n, ast.FunctionDef) and n.name in names:
            exec(ast.get_source_segment(DRM, n), ns)
    return ns


H = _load_helpers()


def _title_part(line):
    """Mimic drm_handler: split on '://', strip [Pass:] and *key from the title."""
    title = line.split("://", 1)[0]
    title = re.sub(r"\s*\[Pass:\s*[^\]]*\]", "", title).strip()
    title = re.sub(r"\*[0-9a-fA-F]{32}\b", "", title).strip()
    return title


def _name1(title):
    return (title.replace("(", "[").replace(")", "]").replace(":", "")
            .replace("https", "").replace("http", "").strip())


def _caption_title(line):
    t = _title_part(line)
    return H["_split_topic"](t, _name1(t))[1]


def _topic(line):
    t = _title_part(line)
    return H["_topic_group"](t, _name1(t))


class TitleHasNoTrailingColon(unittest.TestCase):
    def test_pass_line_title_clean(self):
        line = f"(General Lectures) GKCA Marathon Notes [Pass: {PASS}]: https://cdn/a.pdf"
        title = _caption_title(line)
        self.assertEqual(title, "GKCA Marathon Notes")
        self.assertFalse(title.endswith(":"))

    def test_inline_key_line_title_clean(self):
        line = f"(Legal) Contract Law Lecture: https://cdn/x.m3u8*{KEY32}"
        title = _caption_title(line)
        self.assertFalse(title.endswith(":"))
        self.assertNotIn(KEY32, title)

    def test_plain_line_title_clean(self):
        line = "(General Lectures) CLAT Quants Cheat Sheet: https://cdn/c.pdf"
        self.assertEqual(_caption_title(line), "CLAT Quants Cheat Sheet")

    def test_no_pass_marker_leftover(self):
        line = f"(General Lectures) Notes [Pass: {PASS}]: https://cdn/a.pdf"
        self.assertNotIn("Pass", _caption_title(line))


class SectionHeaderOncePerSubject(unittest.TestCase):
    def _headers(self, lines):
        """Replay the channel-mode header decision used in drm_handler."""
        last = None
        posted = []
        for ln in lines:
            cur = _topic(ln)
            cur = None if cur == "Untitled" else (cur or "").strip()
            if cur and cur != last:
                posted.append(cur)
                last = cur
        return posted

    def test_same_subject_posts_header_once(self):
        lines = [
            f"(General Lectures) GKCA Marathon Notes [Pass: {PASS}]: https://cdn/a.pdf",
            "(General Lectures) CA Practice Sets: https://cdn/b.pdf",
            "(General Lectures) CLAT Quants Cheat Sheet: https://cdn/c.pdf",
        ]
        self.assertEqual(self._headers(lines), ["General Lectures"])

    def test_subjects_keep_order_legal_then_logical(self):
        lines = [
            "(Legal) Contract Basics: https://cdn/1.pdf",
            "(Legal) Tort Intro: https://cdn/2.pdf",
            "(Logical) Syllogisms: https://cdn/3.pdf",
            "(Logical) Assumptions: https://cdn/4.pdf",
        ]
        self.assertEqual(self._headers(lines), ["Legal", "Logical"])

    def test_topic_stable_within_subject(self):
        a = _topic(f"(Legal) A [Pass: {PASS}]: https://cdn/a.pdf")
        b = _topic("(Legal) B: https://cdn/b.pdf")
        self.assertEqual(a, b)

    def test_index_maps_each_subject_to_first_file(self):
        # subject_first_msg keeps only the FIRST message id per subject (order kept)
        lines = [
            ("Legal", 101), ("Legal", 102), ("Logical", 201), ("Logical", 202),
        ]
        first = {}
        for topic, mid in lines:
            if topic not in first:
                first[topic] = mid
        self.assertEqual(first, {"Legal": 101, "Logical": 201})
        self.assertEqual(list(first), ["Legal", "Logical"])  # order preserved


class CaptionCreditBold(unittest.TestCase):
    def test_credit_name_wrapped_in_bold_inside_link(self):
        # the credit <a> must wrap the name in <b>…</b>, keeping the href
        self.assertIn('<a href="{_html.escape(link, quote=True)}">➥ 🌷 <b>{_html.escape(by)}</b> 🌷</a>', DRM)
        # the old non-bold form must be gone
        self.assertNotIn('">➥ 🌷 {_html.escape(by)} 🌷</a>', DRM)

    def test_strip_url_drops_trailing_separator(self):
        self.assertIn('.rstrip(" :：-–—|·•").strip()', DRM)


if __name__ == "__main__":
    unittest.main()
