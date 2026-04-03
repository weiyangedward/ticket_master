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


def fetch_dynamic(
    url: str,
    timeout: int = 30,
    target_date: Optional[str] = None,
    post_load_js: Optional[str] = None,
) -> Tuple[str, Optional[str]]:
    """
    Return (html, screenshot_path) using a headless Chromium browser.
    If target_date (YYYY-MM-DD) is provided, navigate the calendar to that month
    before capturing the page.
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

        # Run optional post-load JS (e.g. to select a date via a form widget)
        if post_load_js and target_date:
            from datetime import date as _date
            d = _date.fromisoformat(target_date)
            js = post_load_js.format(
                date_iso=target_date,
                date_dmy=d.strftime("%d/%m/%Y"),
            )
            page.evaluate(js)
            page.wait_for_timeout(2000)
            page.wait_for_load_state("networkidle", timeout=10000)

        # Navigate calendar to target month and click the date if specified
        if target_date and not post_load_js:
            _navigate_to_month(page, target_date, timeout)
            _click_target_date(page, target_date)

        html = page.content()
        page.screenshot(path=screenshot_path, full_page=True)
        browser.close()

    return html, screenshot_path


def _navigate_to_month(page: "Any", target_date: str, timeout: int) -> None:
    """
    Click the calendar's next-month arrow until the target month/year is visible.
    Gives up after 18 clicks (1.5 years forward) to avoid infinite loops.
    """
    from datetime import date as _date

    target = _date.fromisoformat(target_date)
    target_month_str = target.strftime("%B %Y").lower()  # e.g. "july 2026"

    # Dismiss cookie banners first so they don't block clicks
    for cookie_sel in ["button.btn-cookies-primary", "button[id*='accept']", "#onetrust-accept-btn-handler"]:
        try:
            btn = page.query_selector(cookie_sel)
            if btn and btn.is_visible():
                btn.click()
                page.wait_for_timeout(500)
                break
        except Exception:
            pass

    # Ordered from most-specific to most-generic
    next_btn_selectors = [
        # react-dates (DayPicker) — used by Sagrada Família and many others
        "[class*='DayPickerNavigation_rightButton']",
        "[class*='DayPickerNavigation_button__horizontal']:last-child",
        # Generic patterns
        "button[aria-label*='next month' i]",
        "button[aria-label*='next' i]",
        ".calendar__next",
        ".datepicker-next",
        "[class*='next'][class*='month']",
        "[class*='arrow-right']",
        "[class*='chevron-right']",
    ]

    def _current_month_matches() -> bool:
        # Check only visible CalendarMonth captions (react-dates keeps hidden months in DOM)
        try:
            captions = page.query_selector_all(".CalendarMonth_caption")
            for cap in captions:
                if cap.is_visible() and target_month_str in cap.inner_text().lower():
                    return True
        except Exception:
            pass
        return False

    if _current_month_matches():
        return

    next_btn = None
    for sel in next_btn_selectors:
        try:
            btn = page.query_selector(sel)
            if btn and btn.is_visible():
                next_btn = btn
                break
        except Exception:
            continue

    if next_btn is None:
        return  # Can't navigate — fall back to whatever month is shown

    for _ in range(18):
        if _current_month_matches():
            break
        try:
            # Use JS click to bypass overlapping elements (e.g. sticky headers)
            page.evaluate(
                """(sel) => {
                    const el = document.querySelector(sel);
                    if (el) el.click();
                }""",
                next_btn_selectors[0],
            )
            page.wait_for_timeout(800)
            # Re-query — react-dates replaces DOM nodes after each navigation
            for sel in next_btn_selectors:
                try:
                    btn = page.query_selector(sel)
                    if btn and btn.is_visible():
                        next_btn = btn
                        break
                except Exception:
                    continue
        except Exception:
            break


def _click_target_date(page: "Any", target_date: str) -> None:
    """
    Click the specific target date cell in the calendar (react-dates / DayPicker).
    This triggers time-slot loading so Claude can see real availability.
    """
    from datetime import date as _date
    d = _date.fromisoformat(target_date)
    # react-dates sets aria-label like "Sunday, April 19, 2026"
    aria_label = d.strftime("%A, %B %-d, %Y")  # e.g. "Sunday, April 19, 2026"
    try:
        page.evaluate(
            """(label) => {
                const el = document.querySelector(`[aria-label="${label}"]`);
                if (el) el.click();
            }""",
            aria_label,
        )
        page.wait_for_timeout(1500)
        page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass  # Best-effort — page content still captured even if click fails


def fetch(
    url: str,
    mode: str = "auto",
    timeout: int = 30,
    target_date: Optional[str] = None,
    post_load_js: Optional[str] = None,
) -> Tuple[str, Optional[str]]:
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
        return fetch_dynamic(url, timeout, target_date=target_date, post_load_js=post_load_js)

    html, status = fetch_static(url, timeout)

    if mode == "static":
        return html, None

    # auto: fall back to Playwright if SPA signals detected or non-200
    if status != 200 or _looks_like_spa(html):
        return fetch_dynamic(url, timeout, target_date=target_date, post_load_js=post_load_js)

    return html, None
