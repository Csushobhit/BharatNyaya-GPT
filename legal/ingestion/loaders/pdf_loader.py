from __future__ import annotations

from pathlib import Path

import pymupdf

from legal.ingestion.raw_document import RawDocument, RawPage


class PDFLoader:
    """Loads a PDF into the normalized RawDocument representation."""

    def load(self, source_path: str | Path) -> RawDocument:
        path = Path(source_path)

        if not path.exists():
            raise FileNotFoundError(
                f"PDF not found: {path}"
            )

        if path.suffix.lower() != ".pdf":
            raise ValueError(
                f"Expected a PDF file: {path}"
            )

        document = pymupdf.open(path)

        try:
            pages = [
                RawPage(
                    pdf_page_number=page_number,
                    text=page.get_text("text"),
                )
                for page_number, page in enumerate(
                    document,
                    start=1,
                )
            ]

            metadata = {
                key: str(value)
                for key, value in document.metadata.items()
                if value
            }

            return RawDocument(
                source_path=str(path),
                total_pages=len(document),
                pages=pages,
                metadata=metadata,
            )

        finally:
            document.close()