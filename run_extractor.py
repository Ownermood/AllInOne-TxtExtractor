"""Dedicated entrypoint to run ONLY the TXT Downloader (Extractor) bot.

Usage:
    python run_extractor.py
    # Optional separate token in .env: EXTRACTOR_BOT_TOKEN=<token>
"""

import os
import sys

os.environ["BOT_MODE"] = "extractor"

if os.path.expanduser("~/scripts") not in sys.path:
    sys.path.insert(0, os.path.expanduser("~/scripts"))

from Extractor.core import compat  # noqa: F401
from Extractor.__main__ import run

if __name__ == "__main__":
    run()
