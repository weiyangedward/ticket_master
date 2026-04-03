from __future__ import annotations

import logging
from datetime import date as _date
from typing import Any

import httpx

from .config import ApiCheckConfig
from .interpreter import AvailabilityResult

log = logging.getLogger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _resolve_field(data: Any, path: str) -> Any:
    """Navigate a dotted path like '0.hihaPlaces' into parsed JSON."""
    for part in path.split("."):
        if isinstance(data, list):
            data = data[int(part)]
        else:
            data = data[part]
    return data


def check_via_api(cfg: ApiCheckConfig, date: str) -> AvailabilityResult:
    d = _date.fromisoformat(date)
    body = cfg.body.format(
        date_iso=date,
        date_dmy=d.strftime("%d/%m/%Y"),
        date_dmy_dash=d.strftime("%d-%m-%Y"),
    )

    headers = {"User-Agent": _USER_AGENT, **cfg.headers}

    log.info("API check: %s %s  date=%s", cfg.method, cfg.url, date)
    resp = httpx.request(
        method=cfg.method,
        url=cfg.url,
        content=body.encode() if cfg.method.upper() == "POST" else None,
        params=body if cfg.method.upper() == "GET" else None,
        headers=headers,
        timeout=15,
        follow_redirects=True,
    )
    resp.raise_for_status()
    # Some older sites (JSP/Java) respond in Latin-1 rather than UTF-8
    try:
        data = resp.json()
    except UnicodeDecodeError:
        import json
        data = json.loads(resp.content.decode("latin-1"))

    value = _resolve_field(data, cfg.available_field)
    available = bool(eval(cfg.available_when, {"value": value}))  # noqa: S307

    log.info("API response: field=%s value=%s available=%s", cfg.available_field, value, available)

    return AvailabilityResult(
        available=available,
        reasoning=f"API field '{cfg.available_field}' = {value} ({cfg.available_when})",
        price=None,
        details=None,
    )
