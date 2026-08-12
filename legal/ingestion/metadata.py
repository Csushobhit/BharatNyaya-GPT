from pathlib import Path

from legal.domain.legal_models import (
    LegalDocument,
    LegalDocumentType,
)
from legal.ingestion.raw_document import RawDocument


class LegalMetadataExtractor:
    """Creates normalized metadata for a source document."""

    def extract(
        self,
        raw_document: RawDocument,
    ) -> LegalDocument:
        path = Path(raw_document.source_path)

        document_id = self._build_document_id(path)
        document_type = self._detect_document_type(path)

        title = self._extract_title(
            raw_document,
            document_type,
        )

        return LegalDocument(
            document_id=document_id,
            title=title,
            document_type=document_type,
            source_path=raw_document.source_path,
            total_pages=raw_document.total_pages,
            metadata=raw_document.metadata,
        )

    @staticmethod
    def _build_document_id(path: Path) -> str:
        name = path.stem.lower()

        if "bharatiya" in name or "nyaya" in name:
            return "bns_2023"

        if "constitution" in name:
            return "constitution_2026"

        raise ValueError(
            f"Unable to determine document ID from filename: {path.name}"
        )

    @staticmethod
    def _detect_document_type(
        path: Path,
    ) -> LegalDocumentType:
        name = path.stem.lower()

        if "bharatiya" in name or "nyaya" in name:
            return LegalDocumentType.ACT

        if "constitution" in name:
            return LegalDocumentType.CONSTITUTION

        raise ValueError(
            f"Unable to determine document type from filename: {path.name}"
        )

    @staticmethod
    def _extract_title(
        raw_document: RawDocument,
        document_type: LegalDocumentType,
    ) -> str:
        if document_type == LegalDocumentType.ACT:
            return "The Bharatiya Nyaya Sanhita, 2023"

        if document_type == LegalDocumentType.CONSTITUTION:
            return "The Constitution of India"

        raise ValueError(
            f"Unsupported document type: {document_type}"
        )