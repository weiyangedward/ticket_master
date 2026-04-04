from __future__ import annotations

import os
from pathlib import Path
from typing import List, Literal, Optional

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator, model_validator

load_dotenv()


class Child(BaseModel):
    age: int = Field(..., ge=0, le=17, description="Child age in years")


class DomCheckConfig(BaseModel):
    """
    Playwright-based DOM check — loads the page, navigates to the target date's
    month, and reads a specific element attribute to determine availability.

    Placeholders in `selector`:
      {date_long}  — e.g. "Sunday, April 19, 2026"
    """
    url: str
    selector: str          # CSS selector with optional {date_long} placeholder
    attribute: str = "aria-label"
    unavailable_contains: str  # If attribute contains this string → not available
    # If set, click the date cell then check if this text appears on the page.
    # Lets you confirm time-slot availability after date selection.
    page_unavailable_text: Optional[str] = None


class ApiCheckConfig(BaseModel):
    """
    Optional direct API check — bypasses Playwright + Claude entirely.
    The endpoint is called once per date; availability is determined by
    evaluating `available_field` from the JSON response against `available_when`.

    Placeholders in `body`:
      {date_iso}      YYYY-MM-DD
      {date_dmy}      DD/MM/YYYY
      {date_dmy_dash} DD-MM-YYYY
    """
    url: str
    method: str = "POST"
    body: str = ""
    headers: dict = Field(default_factory=dict)
    # Dotted path into JSON response, e.g. "0.hihaPlaces" → response[0]["hihaPlaces"]
    available_field: str
    # Python expression evaluated with `value` set to the field's value
    available_when: str = "value > 0"


class TargetConfig(BaseModel):
    url: str = Field(..., description="Ticket page URL to monitor")
    dates: List[str] = Field(..., description="Target dates to check (YYYY-MM-DD)")
    post_load_js: Optional[str] = Field(None, description="JS to run after page load; use {date_iso} and {date_dmy} placeholders")
    api_check: Optional[ApiCheckConfig] = Field(None, description="Direct API check config; bypasses scraper+Claude")
    dom_check: Optional[DomCheckConfig] = Field(None, description="DOM attribute check via Playwright; bypasses Claude")
    adults: int = Field(..., ge=1, le=20)
    children: List[Child] = Field(default_factory=list)

    @field_validator("dates")
    @classmethod
    def validate_dates(cls, v: List[str]) -> List[str]:
        from datetime import date
        for d in v:
            try:
                date.fromisoformat(d)
            except ValueError:
                raise ValueError(f"date must be YYYY-MM-DD, got: {d!r}")
        return v

    @property
    def children_description(self) -> str:
        if not self.children:
            return "no children"
        ages = ", ".join(str(c.age) for c in self.children)
        n = len(self.children)
        return f"{n} {'child' if n == 1 else 'children'}, ages {ages}"


class MonitoringConfig(BaseModel):
    check_interval_seconds: int = Field(60, ge=10)
    stop_after_found: bool = True
    scraper_mode: Literal["static", "dynamic", "auto"] = "auto"
    request_timeout_seconds: int = Field(30, ge=5, le=120)


class ClaudeConfig(BaseModel):
    model: str = "claude-haiku-4-5-20251001"
    max_tokens: int = Field(512, ge=64, le=4096)


class NotificationConfig(BaseModel):
    email_to: str
    email_from: str
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587


class AgentConfig(BaseModel):
    target: TargetConfig
    monitoring: MonitoringConfig = Field(default_factory=MonitoringConfig)
    claude: ClaudeConfig = Field(default_factory=ClaudeConfig)
    notification: NotificationConfig

    # Secrets loaded from environment
    anthropic_api_key: str = Field(default="", exclude=True)
    smtp_password: str = Field(default="", exclude=True)

    @model_validator(mode="after")
    def load_secrets(self) -> "AgentConfig":
        self.anthropic_api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        self.smtp_password = os.environ.get("SMTP_PASSWORD", "")
        return self

    def validate_secrets(self) -> None:
        missing = []
        if not self.anthropic_api_key:
            missing.append("ANTHROPIC_API_KEY")
        if not self.smtp_password:
            missing.append("SMTP_PASSWORD")
        if missing:
            raise EnvironmentError(
                f"Missing required environment variables: {', '.join(missing)}\n"
                "Copy .env.example to .env and fill in your values."
            )


def load_config(path: str = "config.yaml") -> AgentConfig:
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(
            f"Config file not found: {path}\n"
            "Copy config.yaml and update it with your settings."
        )
    with config_path.open() as f:
        raw = yaml.safe_load(f)
    return AgentConfig.model_validate(raw)
