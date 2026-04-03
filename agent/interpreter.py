from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import anthropic

from .config import AgentConfig

_PROMPT_DIR = Path(__file__).parent.parent / "prompts"
_MAX_HTML_CHARS = 40_000  # ~10k tokens; keep costs low


@dataclass
class AvailabilityResult:
    available: bool
    reasoning: str
    price: Optional[str] = None
    details: Optional[str] = None


@dataclass
class UrlCorrectionResult:
    suggested_url: str
    confidence: str
    reasoning: str


def _load_prompt(name: str) -> str:
    return (_PROMPT_DIR / name).read_text()


def _extract_json(text: str) -> dict:
    """Extract JSON from Claude's response, stripping any surrounding prose."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"No JSON found in response: {text!r}")
    return json.loads(match.group())


class Interpreter:
    def __init__(self, config: AgentConfig) -> None:
        self._cfg = config
        self._client = anthropic.Anthropic(api_key=config.anthropic_api_key)

    def check_availability(
        self,
        html: str,
        screenshot_path: Optional[str] = None,
        date: Optional[str] = None,
    ) -> AvailabilityResult:
        template = _load_prompt("availability_check.txt")
        screenshot_instruction = ""

        content: list = []

        if screenshot_path and Path(screenshot_path).exists():
            img_data = base64.standard_b64encode(
                Path(screenshot_path).read_bytes()
            ).decode()
            content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": img_data,
                    },
                }
            )
            screenshot_instruction = "A screenshot of the page is provided above."

        prompt = template.format(
            date=date or (self._cfg.target.dates[0] if self._cfg.target.dates else ""),
            adults=self._cfg.target.adults,
            children_description=self._cfg.target.children_description,
            page_content=html[:_MAX_HTML_CHARS],
            screenshot_instruction=screenshot_instruction,
        )
        content.append({"type": "text", "text": prompt})

        response = self._client.messages.create(
            model=self._cfg.claude.model,
            max_tokens=self._cfg.claude.max_tokens,
            messages=[{"role": "user", "content": content}],
        )

        raw = response.content[0].text
        data = _extract_json(raw)
        return AvailabilityResult(
            available=bool(data.get("available", False)),
            reasoning=data.get("reasoning", ""),
            price=data.get("price"),
            details=data.get("details"),
        )

    def suggest_url_correction(
        self, url: str, status_code: int, error: str = ""
    ) -> UrlCorrectionResult:
        template = _load_prompt("url_correction.txt")
        prompt = template.format(url=url, status_code=status_code, error=error)

        response = self._client.messages.create(
            model=self._cfg.claude.model,
            max_tokens=256,
            messages=[{"role": "user", "content": prompt}],
        )

        data = _extract_json(response.content[0].text)
        return UrlCorrectionResult(
            suggested_url=data.get("suggested_url", url),
            confidence=data.get("confidence", "low"),
            reasoning=data.get("reasoning", ""),
        )
