from __future__ import annotations

import logging
import signal
import sys
import time

from .config import AgentConfig
from .orchestrator import Orchestrator
from .state import StateManager

log = logging.getLogger(__name__)


def run_loop(config: AgentConfig) -> None:
    """
    Main monitoring loop. Polls at the configured interval until stopped
    or (if stop_after_found=True) until tickets are found.
    """
    state = StateManager()
    orchestrator = Orchestrator(config, state)
    interval = config.monitoring.check_interval_seconds
    stop_after_found = config.monitoring.stop_after_found

    # Graceful shutdown on Ctrl+C / SIGTERM
    _stop = [False]

    def _handle_signal(sig, frame):
        log.info("Shutdown signal received — stopping after current check.")
        _stop[0] = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    log.info(
        "Starting ticket monitor: url=%s  date=%s  interval=%ds",
        config.target.url,
        config.target.date,
        interval,
    )

    while not _stop[0]:
        try:
            result = orchestrator.poll()
        except Exception as e:
            log.error("Poll failed: %s", e, exc_info=True)
            result = None

        if stop_after_found and result and result.available:
            log.info("Tickets found and stop_after_found=true — exiting.")
            break

        if _stop[0]:
            break

        log.info("Next check in %d seconds.", interval)
        # Sleep in small increments so signal handling is responsive
        for _ in range(interval):
            if _stop[0]:
                break
            time.sleep(1)

    state.close()
    log.info("Monitor stopped.")
