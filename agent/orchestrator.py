from __future__ import annotations

import logging
import os
from typing import Optional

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

    def poll(self) -> AvailabilityResult:
        """Run one check cycle. Returns the availability result."""
        url = self._cfg.target.url
        mode = self._cfg.monitoring.scraper_mode
        timeout = self._cfg.monitoring.request_timeout_seconds

        log.info("Fetching %s (mode=%s)", url, mode)
        html, screenshot_path = fetch(url, mode=mode, timeout=timeout)

        try:
            result = self._interpreter.check_availability(html, screenshot_path)
        finally:
            # Clean up temp screenshot file
            if screenshot_path and os.path.exists(screenshot_path):
                os.remove(screenshot_path)

        was_available = self._state.was_previously_available(url)

        self._state.record(
            url=url,
            available=result.available,
            reasoning=result.reasoning,
            price=result.price,
            details=result.details,
        )

        log.info(
            "Check complete: available=%s price=%s reasoning=%s",
            result.available,
            result.price,
            result.reasoning,
        )

        # Notify only on false → true transition
        if result.available and not was_available:
            log.info("Availability detected — sending email alert")
            send_availability_alert(self._cfg, result)

        return result
