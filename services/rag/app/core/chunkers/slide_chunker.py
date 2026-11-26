from .base_chunker import BaseChunker, ChunkResult


class SlideChunker(BaseChunker):
    """Chunks a pitch deck into one ChunkResult per slide.

    Expected input: list[dict] where each dict has keys:
        - slide_number: int
        - title: str
        - text: str
    """

    def chunk(self, content: list[dict], doc_type: str = "pitch_deck") -> list[ChunkResult]:
        """Produce one ChunkResult per slide.

        Args:
            content: List of slide dicts with slide_number, title, and text keys.
            doc_type: Document type, defaults to "pitch_deck".

        Returns:
            List of ChunkResult, one per slide, in input order.
        """
        results: list[ChunkResult] = []

        for idx, slide in enumerate(content):
            slide_number = slide.get("slide_number", idx + 1)
            title = slide.get("title", "")
            text = slide.get("text", "")
            notes = (slide.get("notes") or "").strip()

            formatted_text = f"[Slide {slide_number}] {title}\n{text}".strip()
            if notes:
                # Speaker notes are part of the slide's content (F27-T03); like all
                # document content they are untrusted data (F02).
                formatted_text += f"\n[Speaker notes] {notes}"

            chunk = ChunkResult(
                text=formatted_text,
                chunk_type="slide",
                metadata={
                    "slide_number": slide_number,
                    "title": title,
                    "doc_type": "pitch_deck",
                },
                chunk_index=idx,
            )
            results.append(chunk)

        return results
