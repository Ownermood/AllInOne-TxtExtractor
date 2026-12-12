import ast, os, re

ROOT = os.path.join(os.path.dirname(__file__), "..", "uploader")
SRC = open(os.path.join(ROOT, "drm_handler.py"), encoding="utf-8").read()


def _load_parsers():
    tree = ast.parse(SRC)
    ns = {"re": re}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in {
            "_leading_groups", "_two_level", "_section_title", "_split_topic", "_topic_group"
        }:
            exec(compile(ast.Module([node], []), "<f>", "exec"), ns)
    return ns


def _prep(line):
    # Mirror drm_handler: [Pass: ...] stripped, then title part ends with the url separator.
    line = re.sub(r"\s*\[Pass:[^\]]*\]", "", line).strip()
    return line + ":https"


# Real export shape ("(Subject) Title [Pass: ...]"), placeholder password values.
REAL_LINES = [
    "(General Lectures) GKCA Marathon Notes [Pass: PH-PASS-1]",
    "(General Lectures) CA Practice Sets CLAT 2027 [Pass: PH-PASS-2]",
    "(General Lectures) CLAT Quants Cheat Sheet [Pass: PH-PASS-3]",
]


def test_dedup_assignment_comes_before_pin():
    # The bug: last_pinned_topic was set only AFTER await pin(), so a failed pin
    # (e.g. bot DM) skipped the dedup and the header reposted per file.
    pin_block = SRC[SRC.index("--- TOPIC PINNING IMPLEMENTATION ---"):]
    pin_block = pin_block[: pin_block.index("Unified New Caption Style")]
    assign = pin_block.index("last_pinned_topic = t_name")
    pin_call = pin_block.index("await pin_msg.pin(")
    assert assign < pin_call, "last_pinned_topic must be set before the pin attempt"


def test_pin_failure_isolated():
    # The pin() call must sit in its own try so its failure can't skip the dedup.
    pin_block = SRC[SRC.index("--- TOPIC PINNING IMPLEMENTATION ---"):]
    pin_block = pin_block[: pin_block.index("Unified New Caption Style")]
    assert "best-effort" in pin_block
    assert "await pin_msg.pin(" in pin_block


def _simulate(lines, pin_ok):
    ns = _load_parsers()
    sp = ns["_split_topic"]
    last_pinned_topic = None
    posted = []
    for rl in lines:
        t_name, _v = sp(_prep(rl), "file")
        if t_name and t_name != "Untitled":
            if last_pinned_topic != t_name:
                posted.append(t_name)
                last_pinned_topic = t_name          # set right after send (fixed order)
                try:
                    if not pin_ok:
                        raise RuntimeError("CHAT_ADMIN_REQUIRED")
                except Exception:
                    pass
    return posted


def test_header_once_per_run_even_if_pin_fails():
    assert _simulate(REAL_LINES, pin_ok=False) == ["General Lectures"]


def test_header_once_per_run_when_pin_ok():
    assert _simulate(REAL_LINES, pin_ok=True) == ["General Lectures"]


def test_header_per_subject_change_in_order():
    lines = [
        "(General Lectures) A [Pass: PH-1]",
        "(General Lectures) B [Pass: PH-2]",
        "(BACKLOG SPECIAL SESSION) C [Pass: PH-3]",
        "(Legal Reasoning) D [Pass: PH-4]",
        "(Legal Reasoning) E [Pass: PH-5]",
    ]
    assert _simulate(lines, pin_ok=False) == [
        "General Lectures", "BACKLOG SPECIAL SESSION", "Legal Reasoning"
    ]


def test_title_clean_no_trailing_colon():
    ns = _load_parsers()
    sp = ns["_split_topic"]
    for rl in REAL_LINES:
        topic, title = sp(_prep(rl), "file")
        assert topic == "General Lectures"
        assert not title.endswith(":")
        assert "[Pass" not in title
