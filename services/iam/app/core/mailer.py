"""Transactional e-mail over SMTP (specs F04-NR-08; F29 D4 e-mail channel).

Configuration (``.env``): ``SMTP_HOST``, ``SMTP_PORT`` (default 1025), ``SMTP_FROM``, optional
``SMTP_USERNAME`` / ``SMTP_PASSWORD`` and ``SMTP_STARTTLS`` (true/false). Locally the Mailpit
container is a real SMTP server (compose service ``mailpit``). For deployment the owner provides
the provider's settings (rule R-EV-07). Missing configuration is an error, never a silent skip.

Messages come from fixed templates; logs carry the template name and recipient DOMAIN only.
"""

from __future__ import annotations

import asyncio
import os
import smtplib
from email.message import EmailMessage

from shared.utils.logging import get_logger

logger = get_logger(__name__)

TEMPLATES: dict[str, tuple[str, str]] = {
    "workspace_deleted": (
        "Your VC-OS startup workspace was deleted",
        "Hello,\n\nThe startup workspace you administered on VC-OS was deleted on {date} at your request. "
        "Its documents, analyses and user accounts have been erased.\n\nIf you did not request this, reply "
        "to this message.\n\n— VC-OS",
    ),
}


class MailNotConfigured(RuntimeError):
    pass


def _send_sync(to: str, subject: str, body: str) -> None:
    host = os.getenv("SMTP_HOST")
    if not host:
        raise MailNotConfigured("SMTP_HOST is not set — ask the owner for SMTP/SES settings (R-EV-07)")
    msg = EmailMessage()
    msg["From"] = os.getenv("SMTP_FROM") or "no-reply@vcos.local"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT") or "1025"), timeout=15) as smtp:
        if (os.getenv("SMTP_STARTTLS") or "false").lower() == "true":
            smtp.starttls()
        user = os.getenv("SMTP_USERNAME")
        if user:
            smtp.login(user, os.getenv("SMTP_PASSWORD", ""))
        smtp.send_message(msg)


async def send_template(to: str, template: str, **params: str) -> None:
    from shared.observability.metrics import EMAILS_SENT_TOTAL

    subject, body = TEMPLATES[template]
    try:
        await asyncio.to_thread(_send_sync, to, subject, body.format(**params))
    except Exception as exc:
        EMAILS_SENT_TOTAL.labels(template=template, outcome="error").inc()
        logger.error("email_send_failed", template=template, error_type=type(exc).__name__)
        raise
    EMAILS_SENT_TOTAL.labels(template=template, outcome="ok").inc()
    logger.info("email_sent", template=template, recipient_domain=to.rsplit("@", 1)[-1])
