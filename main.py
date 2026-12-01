"""Main bot entrypoint — supports Python 3.14, Termux ~/scripts, and optional tgcrypto."""

import os
import sys

# Apply Gemini patch: ensure ~/scripts is on sys.path and load bot_loop_fix + optional tgcrypto
if os.path.expanduser("~/scripts") not in sys.path:
    sys.path.insert(0, os.path.expanduser("~/scripts"))

from Extractor.core import compat  # noqa: F401  # loads bot_loop_fix (with fallback) & optional tgcrypto
from Extractor import LOGGER
from Extractor.__main__ import run
import config

# Expose legacy globals expected by txtExtractor plugins
AUTH_USERS = config.AUTH_USERS
prefixes = config.PREFIXES


if __name__ == "__main__":
    run()
