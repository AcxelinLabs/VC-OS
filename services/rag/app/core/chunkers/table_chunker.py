from .base_chunker import BaseChunker, ChunkResult


class TableChunker(BaseChunker):
    """Chunks financial tables into one ChunkResult per table in markdown format.

    Expected input: list[list[list[str]]]
        - Outer list: collection of tables
        - Middle list: rows in each table
        - Inner list: cell values in each row
    """

    def _table_to_markdown(self, table: list[list[str]]) -> str:
        """Convert a 2D list of strings to markdown pipe table format.

        Args:
            table: List of rows, each row is a list of cell strings.

        Returns:
            Markdown table string.
        """
        if not table:
            return ""

        rows = table
        col_count = max(len(row) for row in rows)

        # Pad all rows to the same column count
        padded_rows = [row + [""] * (col_count - len(row)) for row in rows]

        lines: list[str] = []

        # Header row (first row)
        header = padded_rows[0]
        lines.append("| " + " | ".join(str(cell) for cell in header) + " |")

        # Separator row
        lines.append("| " + " | ".join("---" for _ in header) + " |")

        # Data rows
        for row in padded_rows[1:]:
            lines.append("| " + " | ".join(str(cell) for cell in row) + " |")

        return "\n".join(lines)

    def chunk(self, content: list[list[list[str]]], doc_type: str = "financial_model") -> list[ChunkResult]:
        """Produce one ChunkResult per table in markdown format.

        Args:
            content: List of tables, each table is a list of rows of cell strings.
            doc_type: Document type, defaults to "financial_model" (shared DocType).

        Returns:
            List of ChunkResult, one per table, in input order.
        """
        results: list[ChunkResult] = []

        for table_idx, table in enumerate(content):
            markdown_text = self._table_to_markdown(table)
            row_count = len(table)
            col_count = max((len(row) for row in table), default=0)

            chunk = ChunkResult(
                text=markdown_text,
                chunk_type="table",
                metadata={
                    "table_index": table_idx,
                    "row_count": row_count,
                    "col_count": col_count,
                    "doc_type": doc_type,
                },
                chunk_index=table_idx,
            )
            results.append(chunk)

        return results
