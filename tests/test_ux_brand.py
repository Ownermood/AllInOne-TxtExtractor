"""Regression tests for the shared UX brand/credit helper.

The login extractors show "Extracted by: <brand>" on every file. The brand
must default to CLAT OWNER (owner can override via the CREDIT env). ux.py is
loaded by path because the Extractor package __init__ imports pyrogram, which
is not installed in the test environment.
"""
import importlib.util
import os

_UX_PATH = os.path.join(os.path.dirname(__file__), "..", "Extractor", "core", "ux.py")


def _load_ux():
    spec = importlib.util.spec_from_file_location("ux_under_test", _UX_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_BRAND = "𝐂𝐋𝐀𝐓 𝐎𝐖𝐍𝐄𝐑"  # Unicode-bold, exactly as the owner wrote it


def test_credit_defaults_to_clat_owner():
    ux = _load_ux()
    assert ux.BRAND == _BRAND
    assert ux.credit() == _BRAND


def test_credit_explicit_name_wins():
    ux = _load_ux()
    assert ux.credit("Someone Else") == "Someone Else"
    assert ux.credit("  Spaced  ") == "Spaced"


def test_credit_empty_falls_back_to_brand():
    ux = _load_ux()
    assert ux.credit("") == _BRAND
    assert ux.credit("   ") == _BRAND


def test_credit_link_is_inline_anchor_to_clat_owner():
    ux = _load_ux()
    out = ux.credit_link()
    assert out == f'<a href="https://t.me/CLAT_OWNER">{_BRAND}</a>'


def test_credit_link_override_name_and_link():
    ux = _load_ux()
    out = ux.credit_link("My Brand", "https://t.me/mybrand")
    assert out == '<a href="https://t.me/mybrand">My Brand</a>'


def test_card_has_one_divider_under_title():
    ux = _load_ux()
    out = ux.card("🎯 YESOFFICER", "body line")
    lines = out.split("\n")
    assert lines[0] == "🎯 YESOFFICER"
    assert lines[1] == ux.LINE
    assert lines[2] == "body line"


def test_status_prefixes():
    ux = _load_ux()
    assert ux.ok("x") == "✅ x"
    assert ux.working("x") == "⏳ x"
    assert ux.fail("x") == "❌ x"
    assert ux.info("x") == "👉 x"
