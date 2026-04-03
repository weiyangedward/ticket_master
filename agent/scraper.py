from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional, Tuple

import httpx

# Playwright is imported lazily so the app can start without it installed
_PLAYWRIGHT_AVAILABLE = True
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    _PLAYWRIGHT_AVAILABLE = False

_SPA_SIGNALS = [
    '<div id="root">',
    '<div id="root"/>',
    '<div id="app">',
    '<div id="app"/>',
    "window.__NEXT_DATA__",
    "window.__nuxt__",
]

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


def _looks_like_spa(html: str) -> bool:
    lower = html.lower()
    for signal in _SPA_SIGNALS:
        if signal.lower() in lower:
            return True
    # Heuristic: very little visible text means JS hasn't run yet
    text_chars = sum(1 for c in html if c.isalpha())
    return text_chars < 500


def fetch_static(url: str, timeout: int = 30) -> Tuple[str, int]:
    """Return (html, status_code) via plain HTTP request."""
    headers = {"User-Agent": _USER_AGENT}
    with httpx.Client(follow_redirects=True, timeout=timeout) as client:
        resp = client.get(url, headers=headers)
        return resp.text, resp.status_code


def fetch_dynamic(url: str, timeout: int = 30) -> Tuple[str, Optional[str]]:
    """
    Return (html, screenshot_path) using a headless Chromium browser.
    screenshot_path is a temp file path (caller owns cleanup).
    """
    if not _PLAYWRIGHT_AVAILABLE:
        raise RuntimeError(
            "Playwright is not installed. Run: pip install playwright && playwright install chromium"
        )

    screenshot_path = tempfile.mktemp(suffix=".png")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent=_USER_AGENT,
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.new_page()
        page.goto(url, wait_until="networkidle", timeout=timeout * 1000)
        html = page.content()
        page.screenshot(path=screenshot_path, full_page=True)
        browser.close()

    return html, screenshot_path


def fetch(url: str, mode: str = "auto", timeout: int = 30) -> Tuple[str, Optional[str]]:
    """
    Fetch page content using the configured mode.

    Returns:
        (html, screenshot_path)  — screenshot_path is None for static fetches.

    mode:
        "static"  — always use httpx
        "dynamic" — always use Playwright
        "auto"    — try httpx first; fall back to Playwright if SPA detected
    """
    if mode == "dynamic":
        return fetch_dynamic(url, timeout)

    html, status = fetch_static(url, timeout)

    if mode == "static":
        return html, None

    # auto: fall back to Playwright if SPA signals detected or non-200
    if status != 200 or _looks_like_spa(html):
        return fetch_dynamic(url, timeout)

    return html, None
