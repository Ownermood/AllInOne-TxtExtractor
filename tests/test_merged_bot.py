"""Unit and smoke tests for AllInOne-TxtExtractor merged bot."""

import ast
import asyncio
from base64 import b64encode
import glob
import importlib
import os
import re
import sys
import tempfile
import types
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


def _install_pyrogram_stub_if_missing():
    """Install a minimal pyrogram stub only when pyrogram is not installed in the test environment."""
    try:
        import pyrogram  # noqa: F401
        return
    except ImportError:
        pass

    pyrogram_mod = types.ModuleType("pyrogram")
    errors_mod = types.ModuleType("pyrogram.errors")
    types_mod = types.ModuleType("pyrogram.types")
    session_mod = types.ModuleType("pyrogram.session")

    class _Filter:
        def __and__(self, _other):
            return self

        def __or__(self, _other):
            return self

        def __invert__(self):
            return self

    class _Filters:
        private = _Filter()
        incoming = _Filter()
        text = _Filter()
        document = _Filter()

        def command(self, *_args, **_kwargs):
            return _Filter()

        def user(self, *_args, **_kwargs):
            return _Filter()

        def chat(self, *_args, **_kwargs):
            return _Filter()

        def regex(self, *_args, **_kwargs):
            return _Filter()

    class _Client:
        is_connected = False

        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs

        def on_message(self, *_args, **_kwargs):
            return lambda fn: fn

        def on_callback_query(self, *_args, **_kwargs):
            return lambda fn: fn

    class _FloodWait(Exception):
        def __init__(self, value=0):
            super().__init__(str(value))
            self.value = value
            self.x = value

    pyrogram_mod.Client = _Client
    pyrogram_mod.filters = _Filters()
    pyrogram_mod.idle = AsyncMock()
    errors_mod.FloodWait = _FloodWait
    errors_mod.UserNotParticipant = Exception
    errors_mod.InputUserDeactivated = Exception
    errors_mod.UserIsBlocked = Exception
    errors_mod.PeerIdInvalid = Exception
    errors_mod.RPCError = Exception
    types_mod.Message = MagicMock
    types_mod.User = MagicMock
    types_mod.CallbackQuery = MagicMock
    class _InlineButton:
        def __init__(self, text, callback_data=None, url=None):
            self.text = text
            self.callback_data = callback_data
            self.url = url

    class _InlineMarkup:
        def __init__(self, inline_keyboard):
            self.inline_keyboard = inline_keyboard

    types_mod.InlineKeyboardButton = _InlineButton
    types_mod.InlineKeyboardMarkup = _InlineMarkup
    session_mod.Session = MagicMock
    handlers_mod = types.ModuleType("pyrogram.handlers")
    handlers_mod.MessageHandler = MagicMock
    handlers_mod.CallbackQueryHandler = MagicMock

    sys.modules["pyrogram"] = pyrogram_mod
    sys.modules["pyrogram.errors"] = errors_mod
    sys.modules["pyrogram.types"] = types_mod
    sys.modules["pyrogram.session"] = session_mod
    sys.modules["pyrogram.handlers"] = handlers_mod


_install_pyrogram_stub_if_missing()


class TestStaticIntegrity(unittest.TestCase):
    """Ensure every Python file compiles cleanly and has no legacy Python 3.14 / Pyrogram v1 traps."""

    def test_all_python_files_parse_cleanly(self):
        py_files = sorted(glob.glob(os.path.join(ROOT_DIR, "**", "*.py"), recursive=True))
        self.assertGreaterEqual(len(py_files), 55)
        for path in py_files:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                source = f.read()
            ast.parse(source, filename=path)

    def test_no_filters_edited_or_hard_tgcrypto_or_secrets(self):
        py_files = sorted(glob.glob(os.path.join(ROOT_DIR, "**", "*.py"), recursive=True))
        for path in py_files:
            if path.endswith("test_merged_bot.py"):
                continue
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                txt = f.read()
            tree = ast.parse(txt, filename=path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr == "edited":
                    if isinstance(node.value, ast.Name) and node.value.id == "filters":
                        self.fail(f"Found deprecated filters.edited in {path}")
            self.assertIsNone(
                re.search(r"^import\s+tgcrypto\b", txt, re.M),
                f"Found unguarded top-level `import tgcrypto` in {path}",
            )
            self.assertIsNone(
                re.search(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b", txt),
                f"Found hardcoded Telegram bot token in {path}",
            )
            self.assertNotIn("mongodb+srv://", txt, f"Found hardcoded Mongo URI in {path}")

    def test_all_modules_discovered(self):
        from Extractor.modules import ALL_MODULES

        expected = {
            "start", "txt", "forward", "utils_cmd", "uploader_hub", "broadcast", "plans", "stats",
            "appex_v1", "appex_v2", "appex_v3", "appex_v4", "classplus", "cpd",
            "pw", "careerwill", "adda", "iq", "kdlive", "khan", "exampur", "utk",
            "mypathshala", "rg_vikramjeet", "e1", "vidya", "ocean", "winners",
            "mgconcept", "sam", "findapi", "getappxotp", "freeappx", "freecp", "freepw",
        }
        missing = expected - set(ALL_MODULES)
        self.assertEqual(missing, set(), f"Missing merged modules: {missing}")

    def test_uploader_hub_and_local_db(self):
        from enum import Enum
        from Extractor import app as bot_app, _patch_pyromod_listeners
        from Extractor.core import compat, script  # noqa: F401
        import Easy_F
        import p_bar
        import db as up_db_mod
        from Extractor.modules import uploader_hub

        # Verify pyromod + pyrofork ListenerTypes KeyError regression fix
        class _FakeListenerTypes(Enum):
            MESSAGE = "message"
            CALLBACK_QUERY = "callback_query"

        import Extractor as _ext
        _before = bot_app.listeners
        _patch_pyromod_listeners(bot_app)
        if getattr(_ext, "USING_NATIVE_PYROFORK_LISTEN", False):
            # Native Pyrofork listen: patch must be a no-op.
            self.assertIs(bot_app.listeners, _before)
        else:
            self.assertEqual(bot_app.listeners[_FakeListenerTypes.MESSAGE], [])
            self.assertEqual(bot_app.listeners[_FakeListenerTypes.CALLBACK_QUERY], [])

        # Verify Pyrofork native-listen guard shims pyromod cleanly
        orig_pyromod = sys.modules.pop("pyromod", None)
        orig_pyromod_listen = sys.modules.pop("pyromod.listen", None)
        try:
            bot_app.__class__.listen = AsyncMock()
            self.assertTrue(compat.install_pyrofork_pyromod_guard())
            self.assertIn("pyromod", sys.modules)
            self.assertIn("pyromod.listen", sys.modules)
        finally:
            if hasattr(bot_app.__class__, "listen"):
                delattr(bot_app.__class__, "listen")
            sys.modules.pop("pyromod", None)
            sys.modules.pop("pyromod.listen", None)
            if orig_pyromod is not None:
                sys.modules["pyromod"] = orig_pyromod
            if orig_pyromod_listen is not None:
                sys.modules["pyromod.listen"] = orig_pyromod_listen

        self.assertEqual(Easy_F.hrb(1024), "1.00KiB")
        self.assertTrue(callable(p_bar.progress_bar))
        self.assertIsNotNone(up_db_mod.db)
        from Extractor.modules import start as start_mod

        self.assertGreater(len(start_mod._APPX_LIST), 100)
        self.assertEqual(len(start_mod.CURATED_COACHING_APPS), 49)
        self.assertEqual(len(start_mod.CURATED_PAGE_KBS), 4)
        kb, total_pages, count = start_mod._build_appx_page_kb("A", 0)
        self.assertGreater(count, 0)
        self.assertGreaterEqual(total_pages, 1)
        self.assertIn("menu_uploader_", start_mod._MENU_ROUTES)
        self.assertIn("menu_appx_", start_mod._MENU_ROUTES)
        self.assertIs(start_mod._main_kb(-1), start_mod.MAIN_MENU_KB)

        self.assertIn("UPLOADER SETTINGS PANEL", uploader_hub.build_settings_text())
        self.assertIn("COMPLETE A–Z COMMANDS DIRECTORY", script.HELP_TXT)
        self.assertIn("/t2h", script.HELP_TXT)
        self.assertIn("/origin", script.HELP_TXT)
        self.assertIn("/settings", script.HELP_TXT)

    def test_all_start_callback_imports_exist(self):
        start_path = os.path.join(ROOT_DIR, "Extractor", "modules", "start.py")
        with open(start_path, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=start_path)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("Extractor.modules."):
                mod_name = node.module.split(".")[-1]
                mod_path = os.path.join(ROOT_DIR, "Extractor", "modules", f"{mod_name}.py")
                self.assertTrue(os.path.exists(mod_path), f"Missing module file {mod_path}")
                with open(mod_path, "r", encoding="utf-8", errors="ignore") as mf:
                    mtree = ast.parse(mf.read(), filename=mod_path)
                defined = set()
                for n in mtree.body:
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        defined.add(n.name)
                    elif isinstance(n, ast.Assign):
                        for t in n.targets:
                            if isinstance(t, ast.Name):
                                defined.add(t.id)
                for alias in node.names:
                    self.assertIn(
                        alias.name,
                        defined,
                        f"start.py imports missing symbol `{alias.name}` from `{node.module}`",
                    )

    def test_no_undefined_names_across_modules(self):
        import builtins
        import pathlib
        import symtable

        builtin_names = set(dir(builtins)) | {
            "__file__", "__name__", "__doc__", "__package__",
            "__spec__", "__cached__", "__loader__", "__annotations__", "__class__",
        }
        undef = []
        for sub in ("Extractor/modules", "uploader"):
            for p in sorted((pathlib.Path(ROOT_DIR) / sub).rglob("*.py")):
                src = p.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(src, filename=str(p))
                if any(
                    isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names)
                    for n in ast.walk(tree)
                ):
                    continue
                st = symtable.symtable(src, str(p), "exec")
                mod_def = set(builtin_names)
                for sym in st.get_symbols():
                    if sym.is_assigned() or sym.is_imported() or sym.is_parameter() or sym.is_namespace():
                        mod_def.add(sym.get_name())

                def walk(table, enclosing):
                    local = set(enclosing)
                    for s in table.get_symbols():
                        if (s.is_assigned() or s.is_imported() or s.is_parameter() or s.is_namespace()) and not s.is_global():
                            local.add(s.get_name())
                    for s in table.get_symbols():
                        nm = s.get_name()
                        if s.is_referenced() and not (s.is_assigned() or s.is_imported() or s.is_parameter() or s.is_namespace()):
                            if nm not in local and nm not in mod_def:
                                undef.append(f"{p.relative_to(ROOT_DIR)} [{table.get_name()}]: {nm}")
                    for ch in table.get_children():
                        walk(ch, local)

                walk(st, mod_def)
        self.assertEqual(undef, [], f"Undefined names found: {undef}")

    def test_rg_vikramjeet_url_normalization_and_plans_guards(self):
        stubs = {}
        for mod_name in ("cloudscraper", "aiohttp", "bs4", "Crypto", "Crypto.Cipher", "Crypto.Util", "Crypto.Util.Padding"):
            if mod_name not in sys.modules:
                try:
                    importlib.import_module(mod_name)
                except ImportError:
                    m = types.ModuleType(mod_name)
                    if mod_name == "bs4":
                        m.BeautifulSoup = object
                    elif mod_name == "Crypto.Cipher":
                        m.AES = object
                    elif mod_name == "Crypto.Util.Padding":
                        m.unpad = lambda x, *_a, **_k: x
                    sys.modules[mod_name] = m
                    stubs[mod_name] = m
        try:
            sys.modules.pop("Extractor.modules.rg_vikramjeet", None)
            from Extractor.modules import rg_vikramjeet
            self.assertEqual(
                rg_vikramjeet._normalize_api_base("rgvikramjeetapi.classx.co.in"),
                "https://rgvikramjeetapi.classx.co.in",
            )
            self.assertEqual(
                rg_vikramjeet._normalize_api_base("https://rgvikramjeetapi.classx.co.in/"),
                "https://rgvikramjeetapi.classx.co.in",
            )
            payload_b64 = b64encode(b'{"id":"863338"}').decode().rstrip("=")
            self.assertEqual(rg_vikramjeet._extract_userid_from_token(f"hdr.{payload_b64}.sig"), "863338")
        finally:
            for mod_name in stubs:
                sys.modules.pop(mod_name, None)
            sys.modules.pop("Extractor.modules.rg_vikramjeet", None)

        with open(os.path.join(ROOT_DIR, "Extractor", "modules", "plans.py"), encoding="utf-8") as pf:
            plans_src = pf.read()
        for cmd in ("remove_premium", "chk_premium", "add_premium", "premium_users"):
            self.assertIn(f'filters.command("{cmd}") & filters.user(SUDO_USERS)', plans_src)

    def test_pw_otp_helpers_and_error_logging(self):
        stubs = {}
        for mod_name in ("pytz", "requests"):
            if mod_name not in sys.modules:
                try:
                    importlib.import_module(mod_name)
                except ImportError:
                    m = types.ModuleType(mod_name)
                    if mod_name == "pytz":
                        m.timezone = lambda _tz: None
                    elif mod_name == "requests":
                        m.post = MagicMock()
                        m.get = MagicMock()
                    sys.modules[mod_name] = m
                    stubs[mod_name] = m
        try:
            sys.modules.pop("Extractor.modules.pw", None)
            from Extractor.modules import pw as pw_mod

            self.assertEqual(pw_mod.clean_pw_token("`Bearer eyJabc.def.ghi`"), "eyJabc.def.ghi")
            self.assertEqual(pw_mod.normalize_indian_mobile("+91 98765-43210"), "9876543210")
            self.assertEqual(pw_mod.normalize_indian_mobile("09876543210"), "9876543210")
            self.assertIn("Too many OTP attempts", pw_mod.parse_pw_error(429, '{"error":{"message":"Too many OTP attempts"}}'))
            self.assertIn("Cloudflare/CAPTCHA", pw_mod.parse_pw_error(403, "<html>Just a moment... Cloudflare</html>"))

            # Verify smsType=0 -> smsType=1 fallback on generic error
            resp_fail = MagicMock(status_code=400, text='{"success":false,"error":{"message":"SMS gateway down"}}')
            resp_fail.json.return_value = {"success": False, "error": {"message": "SMS gateway down"}}
            resp_ok = MagicMock(status_code=200, text='{"success":true}')
            resp_ok.json.return_value = {"success": True}
            with patch.object(pw_mod.requests, "post", side_effect=[resp_fail, resp_ok]) as mock_post:
                ok, detail, used = pw_mod.send_pw_otp_sync("9876543210")
                self.assertTrue(ok)
                self.assertEqual(used, 1)
                self.assertIn("WhatsApp", detail)
                self.assertEqual(mock_post.call_count, 2)

            # Verify immediate stop on HTTP 429 (no retry)
            resp_429 = MagicMock(status_code=429, text='{"error":{"message":"Too many requests"}}')
            resp_429.json.return_value = {"error": {"message": "Too many requests"}}
            with patch.object(pw_mod.requests, "post", return_value=resp_429) as mock_post:
                ok, detail, used = pw_mod.send_pw_otp_sync("9876543210")
                self.assertFalse(ok)
                self.assertIn("429", detail)
                self.assertEqual(mock_post.call_count, 1)

            # Verify oauth/token passes required PW headers
            resp_tok = MagicMock(status_code=200, text='{"data":{"access_token":"eyJtok.123.456"}}')
            resp_tok.json.return_value = {"data": {"access_token": "eyJtok.123.456"}}
            with patch.object(pw_mod.requests, "post", return_value=resp_tok) as mock_post:
                tok, err = pw_mod.verify_pw_otp_sync("9876543210", "123456")
                self.assertEqual(tok, "eyJtok.123.456")
                self.assertEqual(err, "")
                sent_headers = mock_post.call_args.kwargs.get("headers", {})
                self.assertEqual(sent_headers.get("client-id"), pw_mod.PW_ORG_ID)
                self.assertIn("randomId", sent_headers)

            # API failure: network exception on get-otp -> clear False with reason (never hangs/silent)
            with patch.object(pw_mod.requests, "post", side_effect=Exception("connection reset")) as mock_post:
                ok, detail, used = pw_mod.send_pw_otp_sync("9876543210")
                self.assertFalse(ok)
                self.assertIn("Network error", detail)
                self.assertEqual(mock_post.call_count, 2)  # tried both sms types

            # API failure: oauth/token returns no token -> (None, reason)
            resp_bad = MagicMock(status_code=400, text='{"error":{"message":"invalid otp"}}')
            resp_bad.json.return_value = {"error": {"message": "invalid otp"}}
            with patch.object(pw_mod.requests, "post", return_value=resp_bad):
                tok, err = pw_mod.verify_pw_otp_sync("9876543210", "000000")
                self.assertIsNone(tok)
                self.assertIn("invalid otp", err)

            # API failure: oauth/token network exception -> (None, Network error)
            with patch.object(pw_mod.requests, "post", side_effect=Exception("timeout")):
                tok, err = pw_mod.verify_pw_otp_sync("9876543210", "000000")
                self.assertIsNone(tok)
                self.assertIn("Network error", err)
        finally:
            for mod_name in stubs:
                sys.modules.pop(mod_name, None)
            sys.modules.pop("Extractor.modules.pw", None)

        with open(os.path.join(ROOT_DIR, "Extractor", "modules", "freepw.py"), encoding="utf-8") as fpf:
            freepw_src = fpf.read()
        self.assertNotIn("await response.read()", freepw_src)
        self.assertIn("parse_pw_error", freepw_src)

    def test_separated_downloader_and_uploader_modes(self):
        import config
        from Extractor.__main__ import get_modules_for_mode
        from Extractor.modules import start as start_mod

        ext_mods = get_modules_for_mode("extractor")
        up_mods = get_modules_for_mode("uploader")
        all_mods = get_modules_for_mode("all")

        self.assertNotIn("uploader_hub", ext_mods)
        self.assertIn("pw", ext_mods)
        self.assertIn("appex_v3", ext_mods)
        self.assertIn("uploader_hub", up_mods)
        self.assertNotIn("pw", up_mods)
        self.assertNotIn("appex_v3", up_mods)
        self.assertEqual(len(all_mods), len(set(ext_mods) | set(up_mods)))

        self.assertIn("menu_downloader_hub_", start_mod._MENU_ROUTES)
        self.assertIn("menu_uploader_", start_mod._MENU_ROUTES)

        orig_mode = config.BOT_MODE
        try:
            config.BOT_MODE = "extractor"
            self.assertIs(start_mod._main_kb(-1), start_mod.EXTRACTOR_ONLY_KB)
            self.assertIn("EXTRACTOR BOT", start_mod._start_text("User", "Member"))
            config.BOT_MODE = "uploader"
            self.assertIs(start_mod._main_kb(-1), start_mod.UPLOADER_ONLY_KB)
            self.assertIn("UPLOAD BOT", start_mod._start_text("User", "Member"))
            config.BOT_MODE = "all"
            self.assertIs(start_mod._main_kb(-1), start_mod.MAIN_MENU_KB)
        finally:
            config.BOT_MODE = orig_mode

        self.assertTrue(os.path.exists(os.path.join(ROOT_DIR, "run_extractor.py")))
        self.assertTrue(os.path.exists(os.path.join(ROOT_DIR, "run_uploader.py")))

        with open(os.path.join(ROOT_DIR, "Extractor", "modules", "freeappx.py"), encoding="utf-8") as faf:
            freeappx_src = faf.read()
        self.assertNotIn("Did Not Found Course_id :", freeappx_src)
        self.assertIn("_extract_appx_video_entries", freeappx_src)
        self.assertIn("Locked / login-only items", freeappx_src)

    def test_freecp_ui_cleanup_english_brand_and_paid_skip(self):
        import ast

        path = os.path.join(ROOT_DIR, "Extractor", "modules", "freecp.py")
        with open(path, encoding="utf-8") as fcp:
            src = fcp.read()

        # Compiles cleanly.
        ast.parse(src)

        # Shared UI helpers are used (English cards + CLAT OWNER brand + filenames).
        self.assertIn("from Extractor.core import ux", src)
        self.assertIn("ux.credit_link()", src)
        self.assertIn('ux.fname("CLAT OWNER"', src)

        # Paid courses are detected and surfaced/skipped up front.
        self.assertIn("def _is_paid_course", src)
        self.assertIn("🔒 Paid, needs login", src)

        # No raw exception or HTTP body is shown back to the user via reply_text/edit.
        for m in re.finditer(r"(?:reply_text|\.edit)\(\s*f?\"[^\"]*\{(e|exc|err_body)\}", src):
            self.fail(f"freecp leaks a raw error to the user: {m.group(0)!r}")

        # Leftover Hinglish UI strings are gone from the locked/no-content paths.
        self.assertNotIn("bina login", src)
        self.assertNotIn("extract karo", src)

    def test_uploader_pipeline_regression_fixes(self):
        from Extractor.modules import uploader_hub
        import utils as up_utils

        # 1. _safe_answer must call query.answer (NOT recurse infinitely!)
        fake_q = MagicMock()
        fake_q.answer = AsyncMock()
        asyncio.run(uploader_hub._safe_answer(fake_q, "OK", show_alert=True))
        fake_q.answer.assert_awaited_once_with("OK", show_alert=True)

        # 2. SpeedTracker must reset cleanly when a new upload starts (bytes drop)
        tracker = up_utils.SpeedTracker()
        tracker._samples.append((100.0, 50_000_000))
        tracker.update(1024)
        self.assertEqual(len(tracker._samples), 1)
        self.assertGreaterEqual(tracker.speed, 0.0)

        # 3. send_vid must NOT crash when prog.delete() raises or thumbnail is missing
        stubs = {}
        for mod_name in (
            "aiohttp", "aiofiles", "requests", "requests.adapters", "requests.exceptions",
            "urllib3", "urllib3.util", "urllib3.util.retry",
            "Crypto", "Crypto.Cipher", "Crypto.Util", "Crypto.Util.Padding",
        ):
            if mod_name not in sys.modules:
                try:
                    importlib.import_module(mod_name)
                except ImportError:
                    m = types.ModuleType(mod_name)
                    if mod_name == "aiohttp":
                        m.ClientTimeout = lambda **_k: None
                    elif mod_name == "requests.adapters":
                        m.HTTPAdapter = object
                    elif mod_name == "requests.exceptions":
                        m.RequestException = Exception
                    elif mod_name == "urllib3.util.retry":
                        m.Retry = object
                    elif mod_name == "Crypto.Cipher":
                        m.AES = object
                    elif mod_name == "Crypto.Util.Padding":
                        m.unpad = lambda x, *_a, **_k: x
                    sys.modules[mod_name] = m
                    stubs[mod_name] = m

        fake_vid = None
        try:
            sys.modules.pop("saini", None)
            import saini as saini_mod
            with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
                tf.write(b"fake-video-bytes")
                fake_vid = tf.name
            fake_bot = MagicMock()
            fake_bot.send_message = AsyncMock(return_value=MagicMock(delete=AsyncMock()))
            fake_bot.send_video = AsyncMock()
            fake_bot.send_document = AsyncMock()
            fake_m = MagicMock()
            fake_m.reply_text = AsyncMock(return_value=MagicMock(edit=AsyncMock(), delete=AsyncMock()))
            fake_prog = MagicMock()
            fake_prog.delete = AsyncMock(side_effect=RuntimeError("MESSAGE_ID_INVALID"))

            with patch.object(saini_mod, "run_cmd", new=AsyncMock()), patch.object(saini_mod, "duration", return_value=12):
                asyncio.run(
                    saini_mod.send_vid(
                        fake_bot, fake_m, "caption", fake_vid, "/d", "/d", "Test Video", fake_prog, 12345
                    )
                )
            fake_bot.send_video.assert_awaited_once()
            # Ensure missing thumbnail was NOT passed to send_video
            self.assertNotIn("thumb", fake_bot.send_video.call_args.kwargs)
            self.assertFalse(os.path.exists(fake_vid))
        finally:
            if fake_vid and os.path.exists(fake_vid):
                os.remove(fake_vid)
            for mod_name in stubs:
                sys.modules.pop(mod_name, None)
            sys.modules.pop("saini", None)

        # 4. drm_handler static invariants (no shadowing local import shutil, no empty href, no raw .m3u8 r.json())
        with open(os.path.join(ROOT_DIR, "uploader", "drm_handler.py"), encoding="utf-8") as df:
            drm_src = df.read()
        self.assertNotIn("    import shutil", drm_src)
        # Credit link must never be an empty href: the /cc0 caption builder
        # brands CLAT OWNER by default (non-empty t.me link) and only overrides
        # with a user-set Credit, so globals.CR_LINK is still consulted.
        self.assertIn('https://t.me/CLAT_OWNER', drm_src)
        self.assertIn('globals.CR_LINK', drm_src)
        self.assertIn("pin_topic_mode = False", drm_src)

    def test_non_drm_converters_and_utilities(self):
        stubs = {}
        for mod_name in ("requests", "yt_dlp"):
            if mod_name not in sys.modules:
                try:
                    importlib.import_module(mod_name)
                except ImportError:
                    sys.modules[mod_name] = types.ModuleType(mod_name)
                    stubs[mod_name] = sys.modules[mod_name]
        try:
            import html_handler as hh
            import text_handler as th
            import youtube_handler as yh
            import auth as auth_mod

            # html_handler: YouTube embed must be appended and HTML-escaped
            vids, pdfs, others = hh.categorize_urls([
                ("Intro <1>", "https://www.youtube.com/embed/dQw4w9WgXcQ?si=1"),
                ("Notes", "https://cdn.example.com/file.PDF"),
            ])
            self.assertEqual(len(vids), 1)
            self.assertEqual(vids[0][1], "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
            self.assertEqual(len(pdfs), 1)
            rendered = hh.generate_html("Test<Batch>.txt", vids, pdfs, others)
            self.assertIn("Intro &lt;1&gt;", rendered)

            # text_handler: sanitize path traversal / bad filename chars
            self.assertEqual(th._sanitize_txt_name("../../evil:name?.txt"), "evil_name_.txt")

            # youtube_handler: normalize bare video ID & no force_generic_extractor
            self.assertEqual(yh._normalize_yt_entry_url("dQw4w9WgXcQ"), "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
            self.assertEqual(yh._safe_filename("Class 1/2: Intro?"), "Class 1_2_ Intro")

            # auth: ISO timestamp parsing (LocalFallbackDatabase compatibility)
            dt = auth_mod._parse_expiry("2026-12-31T16:45:12.123456")
            self.assertEqual(dt.year, 2026)
            self.assertEqual(dt.month, 12)
        finally:
            for mod_name in stubs:
                sys.modules.pop(mod_name, None)

        with open(os.path.join(ROOT_DIR, "uploader", "youtube_handler.py"), encoding="utf-8") as yf:
            yt_src = yf.read()
        self.assertNotIn("force_generic_extractor", yt_src)

        with open(os.path.join(ROOT_DIR, "uploader", "broadcast.py"), encoding="utf-8") as bf:
            bc_src = bf.read()
        self.assertNotIn(".message_id", bc_src)

    def test_freecp_and_freeappx_without_login_fixes(self):
        stubs = {}
        if "aiohttp" not in sys.modules:
            try:
                importlib.import_module("aiohttp")
            except ImportError:
                aio_mod = types.ModuleType("aiohttp")
                aio_mod.ClientSession = object
                aio_mod.TCPConnector = MagicMock()
                aio_mod.ClientTimeout = lambda total=30: total
                aio_mod.ClientError = Exception
                sys.modules["aiohttp"] = aio_mod
                stubs["aiohttp"] = aio_mod
        if "Extractor" not in sys.modules:
            ext_mod = types.ModuleType("Extractor")
            class _DummyApp:
                def on_message(self, *a, **k):
                    return lambda fn: fn
                def on_callback_query(self, *a, **k):
                    return lambda fn: fn
            ext_mod.app = _DummyApp()
            ext_mod.__path__ = [os.path.join(ROOT_DIR, "Extractor")]
            sys.modules["Extractor"] = ext_mod
            stubs["Extractor"] = ext_mod

        try:
            sys.modules.pop("Extractor.modules.freecp", None)
            sys.modules.pop("Extractor.modules.freeappx", None)
            freecp = importlib.import_module("Extractor.modules.freecp")
            freeappx = importlib.import_module("Extractor.modules.freeappx")

            # freecp helpers
            self.assertEqual(freecp._normalize_org_code("  QSVFN "), "qsvfn")
            self.assertEqual(freecp._normalize_org_code("https://MyOrg.courses.store/?x=1"), "myorg")
            self.assertEqual(freecp._normalize_org_code("abc123.courses.store/courses"), "abc123")
            self.assertEqual(freecp._extract_hash_from_html('{"hash":"tok123"}'), "tok123")
            self.assertEqual(freecp._extract_hash_from_html(r'{\"hash\":\"tok456\"}'), "tok456")

            sample_courses = [
                {"id": 10, "name": "CLAT Crash 2027", "finalPrice": 999},
                {"id": 20, "name": "AILET Mock Series", "finalPrice": 499},
            ]
            self.assertEqual(freecp._select_courses(sample_courses, "0"), [])
            self.assertEqual([c["id"] for _, c in freecp._select_courses(sample_courses, "1&2")], [10, 20])
            self.assertEqual([c["id"] for _, c in freecp._select_courses(sample_courses, "ailet")], [20])
            self.assertEqual([c["id"] for _, c in freecp._select_courses(sample_courses, "all")], [10, 20])

            # freecp recursive preview extraction + locked counting
            class _FakeResp:
                def __init__(self, payload, status=200):
                    self.status = status
                    self._payload = payload
                async def json(self, content_type=None):
                    return self._payload
                async def text(self, errors="replace"):
                    return json.dumps(self._payload)
                async def __aenter__(self):
                    return self
                async def __aexit__(self, *args):
                    return False

            class _FakeSession:
                def get(self, url, params=None, headers=None, timeout=None):
                    fid = (params or {}).get("folderId", 0)
                    if fid == 0:
                        return _FakeResp({"data": [
                            {"id": 1, "contentType": 1, "name": "Folder A"},
                            {"id": 2, "contentType": 2, "name": "Demo Video", "url": "https://cdn.example.com/demo.m3u8"},
                            {"id": 3, "contentType": 2, "name": "Paid Locked Video", "thumbnailUrl": "https://cdn.example.com/t.jpg"},
                        ]})
                    return _FakeResp({"data": [
                        {"id": 4, "contentType": 3, "name": "Free Notes", "url": "https://cdn.example.com/notes.pdf"},
                    ]})

            res, v_cnt, p_cnt, i_cnt, l_cnt = asyncio.run(
                freecp.get_cpwp_course_content(_FakeSession(), {}, "batch_tok")
            )
            self.assertEqual((v_cnt, p_cnt, i_cnt, l_cnt), (1, 1, 0, 1))
            self.assertEqual(len(res), 2)

            # freeappx helpers
            self.assertEqual(
                freeappx._normalize_appx_api_input("minutes12toclatapi.classx.co.in/"),
                "https://minutes12toclatapi.classx.co.in",
            )
            self.assertEqual(
                freeappx._normalize_appx_api_input("http://demoapi.classx.co.in/"),
                "https://demoapi.classx.co.in",
            )
            self.assertIsNone(freeappx._normalize_appx_api_input("utkarsh classes"))
            self.assertEqual(
                freeappx._safe_appx_decrypt("https://cdn.example.com/plain.pdf"),
                "https://cdn.example.com/plain.pdf",
            )
            self.assertEqual(freeappx._safe_appx_decrypt("not-valid-base64!!!"), "")
            deduped = freeappx._dedupe_courses([
                [{"id": "1", "course_name": "A"}, {"id": "2", "course_name": "B"}],
                [{"id": "2", "course_name": "B"}, {"id": "3", "course_name": "C"}],
            ])
            self.assertEqual([c["id"] for c in deduped], ["1", "2", "3"])
            entries = freeappx._extract_appx_video_entries({
                "Title": "Intro: Lec 1",
                "download_link": "https://cdn.example.com/lec1.mp4",
                "pdf_link": "https://cdn.example.com/lec1.pdf",
            })
            self.assertEqual(len(entries), 2)
            self.assertTrue(len(freeappx.find_appx_matching_apis(["classx"])) > 0)
        finally:
            sys.modules.pop("Extractor.modules.freecp", None)
            sys.modules.pop("Extractor.modules.freeappx", None)
            for mod_name in stubs:
                sys.modules.pop(mod_name, None)

        # Static regressions checks on freecp & freeappx
        with open(os.path.join(ROOT_DIR, "Extractor", "modules", "freecp.py"), encoding="utf-8") as cf:
            cp_src = cf.read()
        self.assertNotIn("br, zstd", cp_src)
        self.assertNotIn("{response.text}", cp_src)
        self.assertNotIn("eyJjb3Vyc2VJZCI6IjQ1NjY4Ny", cp_src)

        with open(os.path.join(ROOT_DIR, "Extractor", "modules", "freeappx.py"), encoding="utf-8") as af:
            ap_src = af.read()
        self.assertNotIn("10155562", ap_src)
        self.assertNotIn("eyJ0eXAiOiJKV1Qi", ap_src)
        self.assertNotIn("folder_wise_course == 0", ap_src)


class TestCompatAndDatabase(unittest.TestCase):
    def test_compat_event_loop_and_sanitize(self):
        from Extractor.core.compat import ensure_event_loop, extract_from_txt, sanitize_filename

        loop = ensure_event_loop()
        self.assertFalse(loop.is_closed())
        self.assertEqual(sanitize_filename("Ch: 01 / Intro?*", "def"), "Ch_01_Intro")
        self.assertEqual(sanitize_filename("   ", "fallback"), "fallback")

        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "sample.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write("Lec1:https://example.com/v1.m3u8\n")
                f.write("Notes:https://example.com/n1.pdf\n")
                f.write("Link:https://example.com/page\n")
            summary = extract_from_txt(p)
            self.assertEqual(summary["total"], 3)
            self.assertEqual(len(summary["videos"]), 1)
            self.assertEqual(len(summary["pdfs"]), 1)
            self.assertEqual(len(summary["others"]), 1)

    def test_log_channel_scrub_redacts_secrets(self):
        from Extractor.core import compat

        scrub = compat._scrub_log_text
        # Tokens / sessions must be redacted wherever they are wrapped.
        self.assertIn("[redacted]", scrub("<pre>a1b2c3d4e5f6g7h8i9j0k1l2m3</pre>"))
        self.assertIn("[redacted]", scrub("Token <code>a1b2c3d4e5f6g7h8i9j0k1l2</code>"))
        self.assertIn("[redacted]", scrub("`eyJhbGci.aaaaaaaaaaaaaaaa.bbbbbbbbbbbbbbbb`"))
        self.assertIn("[redacted]", scrub("Authorization: Bearer abcDEF123456ghiJKL"))
        self.assertNotIn("a1b2c3d4e5f6g7h8i9j0k1l2", scrub("<pre>a1b2c3d4e5f6g7h8i9j0k1l2</pre>"))
        # Safe batch summaries (names with spaces / short ids) are left intact.
        self.assertEqual(
            scrub("Batch: Physics Full Course 2026 (JEE)"),
            "Batch: Physics Full Course 2026 (JEE)",
        )

    def test_premium_gate_enforces_owner_sudo_and_expiry(self):
        import datetime as _dt
        import config
        from Extractor.core import func
        from Extractor.core.mongo import plans_db

        async def _run():
            self.assertTrue(await func.is_premium_active(config.OWNER_ID))
            if config.SUDO_USERS:
                self.assertTrue(await func.is_premium_active(config.SUDO_USERS[0]))
            self.assertFalse(await func.is_premium_active(99991))
            await plans_db.add_premium(99992, _dt.datetime.now() + _dt.timedelta(days=3))
            self.assertTrue(await func.is_premium_active(99992))
            await plans_db.add_premium(99993, _dt.datetime.now() - _dt.timedelta(days=1))
            self.assertFalse(await func.is_premium_active(99993))
            await plans_db.remove_premium(99992)
            await plans_db.remove_premium(99993)

        asyncio.run(_run())

    def test_user_settings_persist_per_user(self):
        import db as rootdb

        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "bot.json")
            d = rootdb.LocalFallbackDatabase(p)
            self.assertEqual(d.get_user_settings(50001), {})
            d.save_user_setting(50001, "quality", "720p")
            d.save_user_setting(50001, "thumb", "/d")
            d.save_user_setting(50002, "quality", "1080p")
            # Reload from disk: settings survive a restart and stay per-user.
            d2 = rootdb.LocalFallbackDatabase(p)
            self.assertEqual(d2.get_user_settings(50001), {"quality": "720p", "thumb": "/d"})
            self.assertEqual(d2.get_user_settings(50002), {"quality": "1080p"})
            self.assertEqual(d2.get_user_settings(50003), {})

    def test_settings_persistence_wired_into_uploader(self):
        with open("Extractor/modules/uploader_hub.py", "r", encoding="utf-8") as f:
            src = f.read()
        self.assertIn("_save_user_setting", src)
        self.assertIn("_load_user_settings", src)
        # Tokens must never be persisted (credentials stay session-only).
        self.assertNotIn("cptoken", src.split("_PERSIST_KEYS")[1].split(")")[0])

    def test_eval_refuses_without_owner_and_logs_no_channel(self):
        with open("Extractor/modules/eval.py", "r", encoding="utf-8") as f:
            src = f.read()
        # Both exec entry points guard on a valid OWNER_ID.
        self.assertEqual(src.count("if not OWNER_ID or not message.from_user"), 2)
        # Code output never goes to a log/content channel.
        for leak in ("PREMIUM_LOGS", "CHANNEL_ID", "log_channel"):
            self.assertNotIn(leak, src)

    def test_download_handler_is_premium_gated(self):
        with open("Extractor/modules/uploader_hub.py", "r", encoding="utf-8") as f:
            src = f.read()
        self.assertIn("is_premium_active", src)
        self.assertIn("PREMIUM REQUIRED", src)

    def test_mongo_in_memory_fallback(self):
        from Extractor.core.mongo import plans_db, usersdb

        async def _run():
            await usersdb.add_user(101)
            self.assertTrue(await usersdb.get_user(101))
            await usersdb.del_user(101)
            self.assertFalse(await usersdb.get_user(101))

            await plans_db.add_premium(202, "2099-01-01")
            self.assertIn(202, await plans_db.premium_users())
            await plans_db.remove_premium(202)
            self.assertNotIn(202, await plans_db.premium_users())

        asyncio.run(_run())


class TestGeminiMergedPatches(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if "requests" not in sys.modules:
            try:
                import requests  # noqa: F401
            except ImportError:
                req_mod = types.ModuleType("requests")
                req_mod.get = MagicMock()
                req_mod.post = MagicMock()
                sys.modules["requests"] = req_mod
        if "Crypto" not in sys.modules:
            try:
                import Crypto  # noqa: F401
            except ImportError:
                crypto_mod = types.ModuleType("Crypto")
                cipher_mod = types.ModuleType("Crypto.Cipher")
                util_mod = types.ModuleType("Crypto.Util")
                pad_mod = types.ModuleType("Crypto.Util.Padding")
                cipher_mod.AES = MagicMock()
                pad_mod.unpad = lambda x, _bs: x
                sys.modules["Crypto"] = crypto_mod
                sys.modules["Crypto.Cipher"] = cipher_mod
                sys.modules["Crypto.Util"] = util_mod
                sys.modules["Crypto.Util.Padding"] = pad_mod

    def test_txt_parse_credentials_and_fetch_topics(self):
        txt_mod = importlib.import_module("Extractor.modules.txt")

        self.assertEqual(
            txt_mod.parse_login_credentials("user@mail.com*p@ss*word"),
            ("user@mail.com", "p@ss*word"),
        )
        self.assertEqual(txt_mod.parse_login_credentials("no_star_here"), (None, None))
        self.assertEqual(txt_mod.parse_login_credentials("user*"), (None, None))

        with patch.object(txt_mod.requests, "get") as mock_get:
            txt_mod.fetch_topics_response("rozgarapinew.teachx.in", "12", "34", {"Auth-Key": "appxapi"})
            mock_get.assert_called_once_with(
                "https://rozgarapinew.teachx.in/get/alltopicfrmlivecourseclass?courseid=12&subjectid=34",
                headers={"Auth-Key": "appxapi"},
                timeout=25,
            )

    def test_txt_write_and_summarize(self):
        txt_mod = importlib.import_module("Extractor.modules.txt")
        items = [
            {"Title": "Day 01 : Algebra & Geometry", "download_link": "https://cdn.example.com/class1.m3u8"},
            {"Title": "Notes 01", "pdf_link": "https://cdn.example.com/notes.pdf"},
        ]

        with tempfile.TemporaryDirectory() as tmp:
            out_path, summary = txt_mod.write_decrypted_txt_and_summarize(
                "rozgarapinew.teachx.in", "Maths Batch", items, out_dir=tmp
            )
            self.assertIsNotNone(out_path)
            self.assertTrue(os.path.exists(out_path))
            with open(out_path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("https://cdn.example.com/class1.m3u8", content)
            self.assertIn("https://cdn.example.com/notes.pdf", content)
            self.assertEqual(summary["total"], 2)
            self.assertEqual(len(summary["videos"]), 1)
            self.assertEqual(len(summary["pdfs"]), 1)

    def test_safe_forward_range(self):
        fwd_mod = importlib.import_module("Extractor.modules.forward")

        async def _run():
            msg10 = MagicMock(empty=False)
            msg10.copy = AsyncMock(return_value=MagicMock())
            msg11 = MagicMock(empty=True)
            msg12 = MagicMock(empty=False)
            msg12.copy = AsyncMock(return_value=MagicMock())

            client = MagicMock()
            mapping = {10: msg10, 11: msg11, 12: msg12}
            client.get_messages = AsyncMock(side_effect=lambda _chat, mid: mapping.get(mid))

            # Intentionally reversed start/end to verify min/max normalization
            count = await fwd_mod.safe_forward_range(client, -1001, -1002, 12, 10)
            self.assertEqual(count, 2)
            msg10.copy.assert_awaited_once_with(-1002)
            msg12.copy.assert_awaited_once_with(-1002)

        asyncio.run(_run())


class TestEditTxtSorter(unittest.TestCase):
    def test_sort_preserves_key_pass_and_order(self):
        from Extractor.modules import edit_txt

        sample = [
            "Physics : https://a.m3u8*0123456789abcdef0123456789abcdef\n",
            "Chemistry : https://c.pdf [Pass: my Pass 12]\n",
            "\n",
            "biology : https://b.mp4\n",
            "Physics : https://a2.m3u8*ffffffffffffffffffffffffffffffff\n",
            "Algebra : https://x.pdf\n",
            "   \n",
        ]
        out = edit_txt._sort_txt_lines(sample)

        # Blank / whitespace-only lines dropped
        self.assertEqual(len(out), 5)
        # Sorted A-Z (case-insensitive) by title before first ':'
        self.assertEqual([edit_txt._title_of(l) for l in out],
                         sorted(edit_txt._title_of(l) for l in out))
        self.assertTrue(out[0].startswith("Algebra"))
        # *key preserved byte-exact and same-title order stable
        self.assertTrue(out[-2].endswith("*0123456789abcdef0123456789abcdef"))
        self.assertTrue(out[-1].endswith("*ffffffffffffffffffffffffffffffff"))
        # [Pass: ...] preserved byte-exact
        self.assertIn("[Pass: my Pass 12]", "\n".join(out))

    def test_groups_by_subject_prefix(self):
        from Extractor.modules import edit_txt

        sample = [
            "(Physics) Kinematics : https://p2.m3u8*0123456789abcdef0123456789abcdef\n",
            "(Chemistry) Mole Concept : https://c1.pdf [Pass: my Pass 1]\n",
            "(Physics) Alpha Decay : https://p1.m3u8\n",
            "No Subject Line : https://z.mp4\n",
            "(Chemistry) Atomic Structure : https://c2.pdf\n",
            "\n",
        ]
        out = edit_txt._sort_txt_lines(sample)
        self.assertEqual(len(out), 5)
        # Subjects grouped A-Z, subject-less line last.
        self.assertEqual(
            [edit_txt._subject_of(l) for l in out],
            ["chemistry", "chemistry", "physics", "physics", ""],
        )
        # Titles A-Z inside each subject.
        self.assertTrue(out[0].startswith("(Chemistry) Atomic Structure"))
        self.assertTrue(out[1].startswith("(Chemistry) Mole Concept"))
        self.assertTrue(out[2].startswith("(Physics) Alpha Decay"))
        self.assertTrue(out[3].startswith("(Physics) Kinematics"))
        # *key and [Pass: ...] preserved byte-exact.
        self.assertTrue(out[3].endswith("*0123456789abcdef0123456789abcdef"))
        self.assertIn("[Pass: my Pass 1]", "\n".join(out))

    def test_e2t_wired_into_tools_menu(self):
        from Extractor.modules import edit_txt

        self.assertTrue(hasattr(edit_txt, "e2t_flow"))
        self.assertTrue(hasattr(edit_txt, "e2t_command"))
        start_src = os.path.join(ROOT_DIR, "Extractor", "modules", "start.py")
        with open(start_src, "r", encoding="utf-8") as f:
            src = f.read()
        self.assertIn('callback_data="cmd_e2t_"', src)
        self.assertIn('from Extractor.modules.edit_txt import e2t_flow', src)


if __name__ == "__main__":
    unittest.main()
