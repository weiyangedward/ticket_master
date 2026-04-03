from __future__ import annotations

import logging
import os
from datetime import date as _date
from typing import List

from .api_checker import check_via_api
from .dom_checker import check_via_dom
from .config import AgentConfig
from .interpreter import AvailabilityResult, Interpreter
from .notifier import send_availability_alert
from .scraper import fetch
from .state import StateManager

log = logging.getLogger(__name__)


class Orchestrator:
    def __init__(self, config: AgentConfig, state: StateManager) -> None:
        self._cfg = config
        self._state = state
        self._interpreter = Interpreter(config)

    def poll(self) -> List[AvailabilityResult]:
        """Check all configured dates. Returns one result per date."""
        url = self._cfg.target.url
        mode = self._cfg.monitoring.scraper_mode
        timeout = self._cfg.monitoring.request_timeout_seconds
        results = []
        today = _date.today()

        for date in self._cfg.target.dates:
            if _date.fromisoformat(date) < today:
                log.warning("Skipping past date %s", date)
                continue
            if self._cfg.target.api_check:
                result = check_via_api(self._cfg.target.api_check, date)
            elif self._cfg.target.dom_check:
                result = check_via_dom(
                    self._cfg.target.dom_check, date,
                    timeout=self._cfg.monitoring.request_timeout_seconds,
                )
            else:
                log.info("Fetching %s for date=%s (mode=%s)", url, date, mode)
                html, screenshot_path = fetch(
                    url, mode=mode, timeout=timeout, target_date=date,
                    post_load_js=self._cfg.target.post_load_js,
                )
                try:
                    result = self._interpreter.check_availability(html, screenshot_path, date=date)
                finally:
                    if screenshot_path and os.path.exists(screenshot_path):
                        os.remove(screenshot_path)

            was_available = self._state.was_previously_available(url, date)

            self._state.record(
                url=url,
                date=date,
                available=result.available,
                reasoning=result.reasoning,
                price=result.price,
                details=result.details,
            )

            log.info(
                "date=%s available=%s price=%s reasoning=%s",
                date,
                result.available,
                result.price,
                result.reasoning,
            )

            if result.available and not was_available:
                log.info("Availability detected for %s — sending email alert", date)
                send_availability_alert(self._cfg, result, date)

            results.append(result)

        return results
