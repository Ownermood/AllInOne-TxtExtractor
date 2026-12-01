#!/usr/bin/env python3
"""Launcher script supporting local, Termux, and Heroku/Render deployments."""

import os
import subprocess
import sys

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def run_bot():
    os.makedirs("sessions", exist_ok=True)
    subprocess.run([sys.executable, "-m", "Extractor"], check=True)


if __name__ == "__main__":
    from config import API_HASH, API_ID, BOT_TOKEN

    if not all([API_ID, API_HASH, BOT_TOKEN]):
        sys.exit("⚠️ Missing API_ID, API_HASH, or BOT_TOKEN in environment or .env file.")

    run_bot()
