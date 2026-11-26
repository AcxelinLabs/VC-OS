"""HTML parser using beautifulsoup4."""
from __future__ import annotations

from dataclasses import dataclass, field

from shared.utils.logging import get_logger

from app.core.parsers.hidden_text import HiddenText, remove_hidden_html

logger = get_logger(__name__)


@dataclass
class HtmlParseResult:
    text: str = ""
    title: str = ""
    # F02-T06: text a reader cannot see (removed from ``text``; spans in memory only)
    hidden: HiddenText = field(default_factory=HiddenText)


def html_to_text(html: str) -> tuple[str, str, HiddenText]:
    """Visible text, <title> and the hidden text removed from an HTML string."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")
    # Hidden elements first: <style> blocks are needed to resolve class-based hiding.
    hidden = remove_hidden_html(soup)

    title = ""
    title_tag = soup.find("title")
    if title_tag:
        title = title_tag.get_text(strip=True)

    # Remove non-visible tags
    for tag in soup(["script", "style", "noscript", "head", "meta", "link"]):
        tag.decompose()

    # Extract text with newlines between block elements; collapse blank lines
    text = soup.get_text(separator="\n", strip=True)
    lines = [line for line in text.splitlines() if line.strip()]
    return "\n".join(lines), title, hidden


class HtmlParser:
    """Strip scripts/styles and hidden elements from HTML and extract visible text."""

    def parse(self, data: bytes, encoding: str = "utf-8") -> HtmlParseResult:
        if not data:
            return HtmlParseResult()

        try:
            text, title, hidden = html_to_text(data.decode(encoding, errors="replace"))
            return HtmlParseResult(text=text, title=title, hidden=hidden)
        except Exception as exc:
            logger.warning("html parsing failed: %s", exc)
            return HtmlParseResult()
