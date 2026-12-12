import ast, os, re

SRC = open(os.path.join(os.path.dirname(__file__), "..", "uploader", "origin_handler.py"), encoding="utf-8").read()

def _load_format_caption():
    tree = ast.parse(SRC)
    import typing
    ns = {"re": re, "Any": typing.Any}
    import html as _html
    ns["html"] = _html
    ns["CREDIT_LINK"] = "https://t.me/CLAT_OWNER"
    # minimal _clean_by stub mirroring intent: return name or default
    def _clean_by(v):
        v = (v or "").strip()
        return v or "CLAT OWNER"
    ns["_clean_by"] = _clean_by
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "_format_caption":
            exec(compile(ast.Module([node], []), "<f>", "exec"), ns)
    return ns["_format_caption"]

fc = _load_format_caption()

def test_credit_name_is_bold():
    cap = fc(1, "Notes", "General Lectures", "Origin: Notes & Worksheet", {"extracted_by": "CLAT OWNER"})
    assert "<b>CLAT OWNER</b>" in cap
    assert "➥ 🌷 <b>CLAT OWNER</b> 🌷" in cap

def test_custom_credit_name_is_bold():
    cap = fc(2, "Sheet", "Legal", "Batch", {"extracted_by": "My Name"})
    assert "<b>My Name</b>" in cap

def test_title_no_trailing_colon():
    cap = fc(3, "GKCA Marathon Notes:", "General Lectures", "Batch", {})
    assert "<b>Title:</b> GKCA Marathon Notes\n" in cap
    assert "GKCA Marathon Notes:\n" not in cap

def test_title_no_trailing_dash_or_pipe():
    cap = fc(4, "Legal Reasoning -", "General Lectures", "Batch", {})
    assert "<b>Title:</b> Legal Reasoning\n" in cap

def test_empty_title_falls_back():
    cap = fc(5, "   :  ", "General Lectures", "Batch", {})
    assert "<b>Title:</b> Untitled Lecture\n" in cap

def test_index_zero_padded():
    cap = fc(7, "T", "Top", "B", {})
    assert "<b>Index:</b> 007\n" in cap
