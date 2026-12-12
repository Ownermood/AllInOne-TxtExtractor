"""Tests for the smart AppX input resolver (Extractor/core/appx_resolver.py).

Loaded by file path so it does not import the pyrogram-dependent package.
"""
import importlib.util
import os

_HERE = os.path.dirname(__file__)
_PATH = os.path.abspath(os.path.join(_HERE, "..", "Extractor", "core", "appx_resolver.py"))

_spec = importlib.util.spec_from_file_location("appx_resolver", _PATH)
rz = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rz)


def _api(raw):
    st, api, name, cands = rz.resolve_appx(raw)
    return st, api


def test_website_url_resolves_to_api_host():
    # OWNER's exact failing case
    st, api = _api("https://12minutestoclat.com/")
    assert st == "ok"
    assert api == "minutes12toclatapi.classx.co.in"


def test_website_without_scheme():
    st, api = _api("12minutestoclat.com")
    assert st == "ok"
    assert api == "minutes12toclatapi.classx.co.in"


def test_app_name_digits():
    st, api = _api("12 minutes to clat")
    assert st == "ok"
    assert api == "minutes12toclatapi.classx.co.in"


def test_app_name_spelled_number():
    st, api = _api("twelve minutes to clat")
    assert st == "ok"
    assert api == "minutes12toclatapi.classx.co.in"


def test_direct_api_host_passthrough():
    st, api = _api("minutes12toclatapi.classx.co.in")
    assert st == "ok"
    assert api == "minutes12toclatapi.classx.co.in"


def test_direct_api_host_with_scheme_and_slash():
    st, api = _api("https://yesofficerapi.classx.co.in/")
    assert st == "ok"
    assert api == "yesofficerapi.classx.co.in"


def test_bare_name_resolves():
    st, api = _api("yesofficer")
    assert st == "ok"
    assert api == "yesofficerapi.classx.co.in"


def test_non_appx_site_is_none():
    st, api = rz.resolve_appx("https://randomsite-not-appx-xyz.com/")[:2]
    assert st == "none"


def test_empty_is_none():
    assert rz.resolve_appx("")[0] == "none"
    assert rz.resolve_appx("   ")[0] == "none"


def test_number_word_swap_helpers():
    assert rz._int_to_word(12) == "twelve"
    assert rz._int_to_word(21) == "twentyone"
    assert "twelveminutestoclat" in rz._swap_variants("12minutestoclat")
    assert "12minutestoclat" in rz._swap_variants("twelveminutestoclat")


def test_candidates_shape_when_many():
    # whatever the status, the 4-tuple contract holds
    out = rz.resolve_appx("academy")
    assert isinstance(out, tuple) and len(out) == 4
    st, api, name, cands = out
    assert st in ("ok", "many", "none")
    if st == "many":
        assert all(len(c) == 3 for c in cands)  # (idx, name, api)
        assert all(isinstance(c[0], int) for c in cands)
