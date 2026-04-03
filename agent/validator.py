from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import httpx

from .config import AgentConfig
from .interpreter import Interpreter

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


@dataclass
class ValidationResult:
    reachable: bool
    status_code: int
    error: str
    suggested_url: Optional[str] = None
    suggestion_confidence: Optional[str] = None
    suggestion_reasoning: Optional[str] = None


def validate_url(url: str, config: AgentConfig) -> ValidationResult:
    """
    Check if the URL is reachable. If not, use Claude to suggest a correction.
    """
    status_code = 0
    error = ""

    try:
        with httpx.Client(follow_redirects=True, timeout=10) as client:
            resp = client.head(url, headers={"User-Agent": _USER_AGENT})
            status_code = resp.status_code
            if resp.status_code < 400:
                return ValidationResult(reachable=True, status_code=status_code, error="")
    except httpx.RequestError as e:
        error = str(e)

    # URL is not reachable — ask Claude for a correction
    interpreter = Interpreter(config)
    correction = interpreter.suggest_url_correction(url, status_code, error)

    return ValidationResult(
        reachable=False,
        status_code=status_code,
        error=error,
        suggested_url=correction.suggested_url,
        suggestion_confidence=correction.confidence,
        suggestion_reasoning=correction.reasoning,
    )
