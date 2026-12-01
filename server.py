"""Lightweight HTTP keep-alive helper for StudyIQ and similar modules."""

import requests


def get(url: str, headers: dict | None = None, params: dict | None = None, timeout: int = 25):
    """Perform a GET request and return parsed JSON (used by StudyIQ module)."""
    resp = requests.get(url, headers=headers, params=params, timeout=timeout)
    resp.raise_for_status()
    return resp.json()
