#!/usr/bin/env python3
from __future__ import annotations

import logging
import sys

import click

from agent.config import load_config

class _FlushHandler(logging.StreamHandler):
    def emit(self, record: logging.LogRecord) -> None:
        super().emit(record)
        self.flush()

_handler = _FlushHandler(sys.stderr)
_handler.setFormatter(logging.Formatter(
    fmt="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
))
logging.root.setLevel(logging.INFO)
logging.root.addHandler(_handler)


@click.group()
@click.option("--config", "config_path", default="config.yaml", show_default=True)
@click.pass_context
def cli(ctx: click.Context, config_path: str) -> None:
    """Ticket availability monitoring agent."""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config_path


@cli.command()
@click.pass_context
def run(ctx: click.Context) -> None:
    """Start continuous monitoring loop."""
    from agent.scheduler import run_loop

    config = load_config(ctx.obj["config_path"])
    config.validate_secrets()
    run_loop(config)


@cli.command()
@click.pass_context
def check(ctx: click.Context) -> None:
    """Run a single availability check and print the result (no email sent)."""
    from agent.api_checker import check_via_api
    from agent.interpreter import Interpreter
    from agent.scraper import fetch
    from datetime import date as _date

    config = load_config(ctx.obj["config_path"])
    config.validate_secrets()

    url = config.target.url
    mode = config.monitoring.scraper_mode
    timeout = config.monitoring.request_timeout_seconds
    today = _date.today()

    interpreter = Interpreter(config) if not config.target.api_check else None
    for date in config.target.dates:
        if _date.fromisoformat(date) < today:
            click.echo(f"\n  {date} — skipping (past date)")
            continue

        if config.target.api_check:
            click.echo(f"\nAPI check for date={date} ...")
            result = check_via_api(config.target.api_check, date)
        elif config.target.dom_check:
            from agent.dom_checker import check_via_dom
            click.echo(f"\nDOM check for date={date} ...")
            result = check_via_dom(config.target.dom_check, date, timeout=config.monitoring.request_timeout_seconds)
        else:
            click.echo(f"\nFetching {url} for date={date} ...")
            html, screenshot = fetch(url, mode=mode, timeout=timeout, target_date=date, post_load_js=config.target.post_load_js)
            click.echo("Asking Claude to interpret the page ...")
            result = interpreter.check_availability(html, screenshot, date=date)

        click.echo(f"  Date      : {date}")
        click.echo(f"  Available : {result.available}")
        click.echo(f"  Price     : {result.price or 'unknown'}")
        click.echo(f"  Reasoning : {result.reasoning}")
        if result.details:
            click.echo(f"  Details   : {result.details}")


@cli.command("validate-url")
@click.pass_context
def validate_url(ctx: click.Context) -> None:
    """Validate the configured URL and suggest a correction if it's unreachable."""
    from agent.validator import validate_url as _validate

    config = load_config(ctx.obj["config_path"])
    config.validate_secrets()

    url = config.target.url
    click.echo(f"Validating: {url}")
    result = _validate(url, config)

    if result.reachable:
        click.secho(f"  OK — URL is reachable (HTTP {result.status_code})", fg="green")
        return

    click.secho(
        f"  UNREACHABLE — HTTP {result.status_code}  error: {result.error}", fg="red"
    )

    if result.suggested_url:
        click.echo()
        click.echo(f"  Claude suggests ({result.suggestion_confidence} confidence):")
        click.echo(f"    {result.suggested_url}")
        click.echo(f"    Reason: {result.suggestion_reasoning}")
        click.echo()
        if click.confirm("  Update config.yaml with this URL?"):
            _apply_url_correction(ctx.obj["config_path"], result.suggested_url)
            click.secho("  config.yaml updated.", fg="green")


def _apply_url_correction(config_path: str, new_url: str) -> None:
    import re

    with open(config_path) as f:
        content = f.read()
    content = re.sub(r'(url:\s+")[^"]+(")', rf'\g<1>{new_url}\g<2>', content)
    with open(config_path, "w") as f:
        f.write(content)


@cli.command("test-email")
@click.pass_context
def test_email(ctx: click.Context) -> None:
    """Send a test notification email to verify SMTP settings."""
    from agent.notifier import send_test_email

    config = load_config(ctx.obj["config_path"])
    config.validate_secrets()

    click.echo(f"Sending test email to {config.notification.email_to} ...")
    send_test_email(config)
    click.secho("  Sent! Check your inbox.", fg="green")


if __name__ == "__main__":
    cli()
