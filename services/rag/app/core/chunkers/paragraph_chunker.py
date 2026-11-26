import re

from .base_chunker import BaseChunker, ChunkResult

MAX_WORDS = 375
# Overlap is "last 2 sentences", capped: text without sentence punctuation (tables,
# bullet lists from PDFs) otherwise turns the whole previous block into overlap and
# doubles chunk size (750 words). Cap keeps chunks <= MAX_WORDS + MAX_OVERLAP_WORDS.
# Fixed 2026-11-15, SYS-T17.
MAX_OVERLAP_WORDS = 50


def _word_count(text: str) -> int:
    return len(text.split())


def _split_into_sentences(text: str) -> list[str]:
    """Split text into sentences using simple punctuation-based splitting."""
    # Split on .!? followed by whitespace or end of string
    raw = re.split(r"(?<=[.!?])\s+", text.strip())
    return [s for s in raw if s.strip()]


def _last_n_sentences(text: str, n: int = 2) -> str:
    """Return the last n sentences of the given text."""
    sentences = _split_into_sentences(text)
    if not sentences:
        return ""
    tail = sentences[-n:] if len(sentences) >= n else sentences
    return " ".join(tail)


class ParagraphChunker(BaseChunker):
    """Chunks plain text by splitting on double newlines.

    - Max chunk size: 375 words (~500 tokens).
    - Overlap: last 2 sentences of previous chunk are prepended to the next chunk.
    """

    def chunk(self, content: str, doc_type: str = "") -> list[ChunkResult]:
        """Produce one ChunkResult per paragraph (with overlap between consecutive chunks).

        Args:
            content: Plain text string to chunk.
            doc_type: Document type label for metadata.

        Returns:
            List of ChunkResult objects.
        """
        # Split on one or more blank lines
        raw_paragraphs = re.split(r"\n\n+", content)
        paragraphs = [p.strip() for p in raw_paragraphs if p.strip()]

        # Further split any oversized paragraphs at the word level
        split_paras: list[str] = []
        for para in paragraphs:
            words = para.split()
            if len(words) <= MAX_WORDS:
                split_paras.append(para)
            else:
                # Split into fixed-size word blocks (no overlap at this stage)
                for i in range(0, len(words), MAX_WORDS):
                    block = " ".join(words[i : i + MAX_WORDS])
                    split_paras.append(block)

        results: list[ChunkResult] = []
        overlap_text = ""

        for idx, para in enumerate(split_paras):
            if overlap_text:
                full_text = overlap_text + " " + para
            else:
                full_text = para

            results.append(
                ChunkResult(
                    text=full_text,
                    chunk_type="paragraph",
                    metadata={"paragraph_index": idx, "doc_type": doc_type},
                    chunk_index=idx,
                )
            )

            # Compute overlap for the next chunk: last 2 sentences of the current paragraph,
            # capped at MAX_OVERLAP_WORDS words
            overlap_words = _last_n_sentences(para, n=2).split()
            overlap_text = " ".join(overlap_words[-MAX_OVERLAP_WORDS:])

        return results
