from __future__ import annotations

import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from .config import AgentConfig
from .interpreter import AvailabilityResult


def _build_email(
    config: AgentConfig,
    result: AvailabilityResult,
    date: str,
    subject: str,
) -> MIMEMultipart:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = config.notification.email_from
    msg["To"] = config.notification.email_to

    target = config.target
    price_line = f"<p><strong>Price:</strong> {result.price}</p>" if result.price else ""
    details_line = f"<p><strong>Details:</strong> {result.details}</p>" if result.details else ""

    html_body = f"""
    <html><body>
    <h2>Tickets Available!</h2>
    <p><strong>URL:</strong> <a href="{target.url}">{target.url}</a></p>
    <p><strong>Date:</strong> {date}</p>
    <p><strong>Adults:</strong> {target.adults} &nbsp; <strong>Children:</strong> {target.children_description}</p>
    {price_line}
    {details_line}
    <p><strong>Agent finding:</strong> {result.reasoning}</p>
    <p><em>Checked at {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}</em></p>
    <p><a href="{target.url}" style="background:#2563eb;color:white;padding:10px 20px;text-decoration:none;border-radius:6px;">Book Now</a></p>
    </body></html>
    """

    plain_body = (
        f"Tickets Available!\n\n"
        f"URL: {target.url}\n"
        f"Date: {date}\n"
        f"Adults: {target.adults}  Children: {target.children_description}\n"
        f"Price: {result.price or 'unknown'}\n"
        f"Finding: {result.reasoning}\n"
        f"Checked at: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}\n"
    )

    msg.attach(MIMEText(plain_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))
    return msg


def send_availability_alert(config: AgentConfig, result: AvailabilityResult, date: str) -> None:
    n = config.notification
    subject = f"Tickets available for {date} — {config.target.url}"
    msg = _build_email(config, result, date, subject)

    with smtplib.SMTP(n.smtp_host, n.smtp_port) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.login(n.email_from, config.smtp_password)
        smtp.sendmail(n.email_from, n.email_to, msg.as_string())


def send_test_email(config: AgentConfig) -> None:
    from .interpreter import AvailabilityResult

    fake_result = AvailabilityResult(
        available=True,
        reasoning="This is a test notification — no real ticket check was performed.",
        price="$42.00/adult",
        details="Test email sent successfully.",
    )
    n = config.notification
    date = config.target.dates[0] if config.target.dates else "N/A"
    subject = "[TEST] Ticket agent email test"
    msg = _build_email(config, fake_result, date, subject)

    with smtplib.SMTP(n.smtp_host, n.smtp_port) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.login(n.email_from, config.smtp_password)
        smtp.sendmail(n.email_from, n.email_to, msg.as_string())
