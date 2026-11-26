import re

from .base_chunker import BaseChunker, ChunkResult

MAX_WORDS = 750


def _is_heading(line: str) -> bool:
    """Return True if a line looks like a section heading."""
    stripped = line.strip()
    if not stripped:
        return False
    # ALL CAPS heading (at least 3 chars, not a number-only line)
    if stripped.isupper() and len(stripped) >= 3 and not stripped.replace(" ", "").isdigit():
        return True
    # Markdown ## heading
    if stripped.startswith("##"):
        return True
    # Ends with colon and is short (< 80 chars)
    if stripped.endswith(":") and len(stripped) < 80:
        return True
    return False


def _word_count(text: str) -> int:
    return len(text.split())


def _split_by_double_newline(text: str, max_words: int) -> list[str]:
    """Split text by double newline, further splitting large blocks by paragraph boundaries."""
    paragraphs = re.split(r"\n\n+", text)
    result: list[str] = []
    current_parts: list[str] = []
    current_words = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        words = _word_count(para)
        if current_words + words > max_words and current_parts:
            result.append("\n\n".join(current_parts))
            current_parts = [para]
            current_words = words
        else:
            current_parts.append(para)
            current_words += words

    if current_parts:
        result.append("\n\n".join(current_parts))

    return result


class SectionChunker(BaseChunker):
    """Chunks a plain text document by detecting section headings.

    Splits on:
        - Lines that are ALL CAPS
        - Lines starting with ##
        - Lines ending with : that are < 80 chars

    Max chunk size: 750 words. Oversized sections are split further by double-newline.
    """

    def chunk(self, content: str, doc_type: str = "") -> list[ChunkResult]:
        """Produce one ChunkResult per section (or sub-section if over max words).

        Args:
            content: Plain text string to chunk.
            doc_type: Document type label for metadata.

        Returns:
            List of ChunkResult objects.
        """
        lines = content.splitlines()
        sections: list[tuple[str, list[str]]] = []  # (heading, body_lines)
        current_heading = ""
        current_body: list[str] = []

        for line in lines:
            if _is_heading(line):
                if current_body or current_heading:
                    sections.append((current_heading, current_body))
                current_heading = line.strip()
                current_body = []
            else:
                current_body.append(line)

        # Flush last section
        if current_body or current_heading:
            sections.append((current_heading, current_body))

        results: list[ChunkResult] = []
        chunk_index = 0

        for heading, body_lines in sections:
            body_text = "\n".join(body_lines).strip()
            full_text = f"{heading}\n{body_text}".strip() if heading else body_text

            if not full_text:
                continue

            if _word_count(full_text) <= MAX_WORDS:
                results.append(
                    ChunkResult(
                        text=full_text,
                        chunk_type="section",
                        metadata={"section_title": heading, "doc_type": doc_type},
                        chunk_index=chunk_index,
                    )
                )
                chunk_index += 1
            else:
                # Split oversized section by double newline
                sub_chunks = _split_by_double_newline(body_text, MAX_WORDS)
                for i, sub in enumerate(sub_chunks):
                    sub_text = f"{heading}\n{sub}".strip() if heading and i == 0 else sub
                    results.append(
                        ChunkResult(
                            text=sub_text,
                            chunk_type="section",
                            metadata={"section_title": heading, "doc_type": doc_type},
                            chunk_index=chunk_index,
                        )
                    )
                    chunk_index += 1

        return results
