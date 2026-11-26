"""CSV parser using stdlib csv module."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from shared.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class CsvParseResult:
    text: str = ""
    headers: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)


class CsvParser:
    """Parse CSV bytes into headers, rows, and text representation."""

    def parse(self, data: bytes, encoding: str = "utf-8") -> CsvParseResult:
        if not data:
            return CsvParseResult()

        try:
            text_io = io.StringIO(data.decode(encoding, errors="replace"))
            # Sniff dialect
            sample = text_io.read(4096)
            text_io.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample)
            except csv.Error:
                dialect = csv.excel

            reader = csv.reader(text_io, dialect)
            all_rows: list[list[str]] = list(reader)

            if not all_rows:
                return CsvParseResult()

            headers = all_rows[0]
            rows = all_rows[1:]

            # Build text representation
            lines: list[str] = ["\t".join(headers)]
            for row in rows:
                lines.append("\t".join(row))

            return CsvParseResult(
                text="\n".join(lines),
                headers=headers,
                rows=rows,
            )
        except Exception as exc:
            logger.warning("csv parsing failed: %s", exc)
            return CsvParseResult()
