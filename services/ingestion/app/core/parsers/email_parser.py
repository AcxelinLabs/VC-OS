"""Email parser using stdlib email module."""
from __future__ import annotations

import email
import email.policy
from dataclasses import dataclass, field

from shared.utils.logging import get_logger

from app.core.parsers.hidden_text import HiddenText

logger = get_logger(__name__)


@dataclass
class EmailParseResult:
    subject: str = ""
    sender: str = ""
    recipients: list[str] = field(default_factory=list)
    date: str = ""
    body: str = ""
    attachments: list[str] = field(default_factory=list)
    # F02-T06: hidden HTML removed from ``body`` (only when the body comes from the HTML part)
    hidden: HiddenText = field(default_factory=HiddenText)


class EmailParser:
    """Parse raw email bytes into structured components."""

    def parse(self, data: bytes) -> EmailParseResult:
        if not data:
            return EmailParseResult()

        try:
            msg = email.message_from_bytes(data, policy=email.policy.default)

            subject = str(msg.get("Subject", ""))
            sender = str(msg.get("From", ""))
            to_header = str(msg.get("To", ""))
            date = str(msg.get("Date", ""))
            recipients = [r.strip() for r in to_header.split(",") if r.strip()]

            body, hidden = self._extract_body(msg)
            attachments = self._list_attachments(msg)

            return EmailParseResult(
                subject=subject,
                sender=sender,
                recipients=recipients,
                date=date,
                body=body,
                attachments=attachments,
                hidden=hidden,
            )
        except Exception as exc:
            logger.warning("email parsing failed: %s", exc)
            return EmailParseResult()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _extract_body(self, msg: email.message.Message) -> tuple[str, HiddenText]:
        plain_parts: list[str] = []
        html_parts: list[str] = []

        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                disposition = str(part.get("Content-Disposition", ""))
                if "attachment" in disposition:
                    continue
                if content_type == "text/plain":
                    try:
                        plain_parts.append(
                            part.get_payload(decode=True).decode(
                                part.get_content_charset() or "utf-8", errors="replace"
                            )
                        )
                    except Exception:
                        pass
                elif content_type == "text/html":
                    try:
                        html_raw = part.get_payload(decode=True).decode(
                            part.get_content_charset() or "utf-8", errors="replace"
                        )
                        html_parts.append(html_raw)
                    except Exception:
                        pass
        else:
            content_type = msg.get_content_type()
            try:
                payload = msg.get_payload(decode=True)
                if payload:
                    decoded = payload.decode(
                        msg.get_content_charset() or "utf-8", errors="replace"
                    )
                    if content_type == "text/plain":
                        plain_parts.append(decoded)
                    elif content_type == "text/html":
                        html_parts.append(decoded)
            except Exception:
                pass

        if plain_parts:
            return "\n".join(plain_parts), HiddenText()

        # Fallback: visible text of the HTML parts (hidden elements removed, F02-T06)
        if html_parts:
            from app.core.parsers.html_parser import html_to_text

            text_parts: list[str] = []
            hidden = HiddenText()
            for html in html_parts:
                text, _title, part_hidden = html_to_text(html)
                text_parts.append(text)
                hidden.merge(part_hidden)
            return "\n".join(text_parts), hidden

        return "", HiddenText()

    def _list_attachments(self, msg: email.message.Message) -> list[str]:
        names: list[str] = []
        for part in msg.walk():
            disposition = str(part.get("Content-Disposition", ""))
            if "attachment" in disposition:
                filename = part.get_filename()
                if filename:
                    names.append(filename)
        return names
