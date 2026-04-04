from __future__ import annotations

"""
DOM-based availability checker using Playwright.
Reads a specific element's attribute directly rather than sending the page to Claude.
Used for sites like Sagrada Família where availability is encoded in aria-labels.
"""

import logging
from datetime import date as _date

from .config import DomCheckConfig
from .interpreter import AvailabilityResult
from .scraper import _PLAYWRIGHT_AVAILABLE, _USER_AGENT, _navigate_to_month

log = logging.getLogger(__name__)


def check_via_dom(cfg: DomCheckConfig, target_date: str, timeout: int = 30) -> AvailabilityResult:
    if not _PLAYWRIGHT_AVAILABLE:
        raise RuntimeError("Playwright is not installed.")

    from playwright.sync_api import sync_playwright

    d = _date.fromisoformat(target_date)
    # e.g. "Sunday, April 19, 2026"
    date_long = d.strftime("%A, %B %-d, %Y")

    selector = cfg.selector.format(date_long=date_long)

    log.info("DOM check: selector=%r  date=%s", selector, target_date)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent=_USER_AGENT,
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.new_page()
        page.goto(cfg.url, wait_until="networkidle", timeout=timeout * 1000)

        # Dismiss cookie banners
        for cookie_sel in ["button.btn-cookies-primary", "#onetrust-accept-btn-handler"]:
            try:
                btn = page.query_selector(cookie_sel)
                if btn and btn.is_visible():
                    btn.click()
                    page.wait_for_timeout(500)
                    break
            except Exception:
                pass

        # Navigate to target month
        _navigate_to_month(page, target_date, timeout)

        el = page.query_selector(selector)
        if el is None:
            return AvailabilityResult(
                available=False,
                reasoning=f"Date cell not found in DOM for {target_date} (selector: {selector!r})",
            )

        attr_value = el.get_attribute(cfg.attribute) or ""
        date_available = cfg.unavailable_contains not in attr_value

        reasoning: str
        available: bool

        if not date_available:
            available = False
            reasoning = f"aria-label={attr_value!r} — contains {cfg.unavailable_contains!r}"
        elif cfg.page_unavailable_text:
            # Date cell looks open — click it and check if time slots load
            page.evaluate("el => el.click()", el)
            page.wait_for_timeout(2000)
            page_text = page.inner_text("body")
            if cfg.page_unavailable_text in page_text:
                available = False
                reasoning = f"aria-label={attr_value!r} — date selectable but timeslot section shows {cfg.page_unavailable_text!r}"
            else:
                available = True
                reasoning = f"aria-label={attr_value!r} — date selectable and no {cfg.page_unavailable_text!r} found"
        else:
            available = True
            reasoning = f"aria-label={attr_value!r} — no blocking indicator"

        log.info(
            "DOM result: date=%s attr=%r available=%s",
            target_date,
            attr_value[:80],
            available,
        )

        browser.close()

    return AvailabilityResult(
        available=available,
        reasoning=reasoning,
        price=None,
        details=None,
    )
