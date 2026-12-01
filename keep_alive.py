"""Flask keep-alive background thread for PaaS deployments (Render/Koyeb/Heroku)."""

import os
import threading
from flask import Flask

web_app = Flask("AllInOneTxtExtractor")


@web_app.route("/")
def home():
    return "All-in-One TXT Extractor Bot is running!"


def _run():
    port = int(os.environ.get("PORT", 8080))
    web_app.run(host="0.0.0.0", port=port, use_reloader=False)


def keep_alive():
    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    return thread
