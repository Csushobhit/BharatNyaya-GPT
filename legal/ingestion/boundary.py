from __future__ import annotations

from legal.ingestion.raw_document import RawDocument


class DocumentBoundaryDetector:
    """Identifies the beginning of substantive legal content."""

    def find_start_page(
        self,
        raw_document: RawDocument,
        document_type: str,
    ) -> int:
        if document_type == "act":
            return self._find_bns_start(raw_document)

        if document_type == "constitution":
            return self._find_constitution_start(raw_document)

        raise ValueError(
            f"Unsupported document type: {document_type}"
        )

    @staticmethod
    def _find_bns_start(
        raw_document: RawDocument,
    ) -> int:
        for page in raw_document.pages:
            text = page.text

            if (
                "ACT NO. 45 OF 2023" in text
                and "BE it enacted by Parliament" in text
                and "CHAPTER I" in text
            ):
                return page.pdf_page_number

        raise ValueError(
            "Unable to locate substantive BNS text."
        )

    @staticmethod
    def _find_constitution_start(
        raw_document: RawDocument,
    ) -> int:
        for page in raw_document.pages:
            text = page.text

            if (
                "PREAMBLE" in text
                and "WE, THE PEOPLE OF INDIA" in text
            ):
                return page.pdf_page_number

        raise ValueError(
            "Unable to locate substantive Constitution text."
        )