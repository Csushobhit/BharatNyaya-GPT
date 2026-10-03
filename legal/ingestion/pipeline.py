from __future__ import annotations

from pathlib import Path

from legal.domain.legal_models import (
    LegalChunk,
    LegalDocument,
    LegalUnit,
)
from legal.ingestion.chunker import LegalChunker
from legal.ingestion.loaders.pdf_loader import PDFLoader
from legal.ingestion.metadata import LegalMetadataExtractor
from legal.ingestion.raw_document import RawDocument
from legal.ingestion.structure import LegalStructureExtractor


class LegalIngestionPipeline:
    def __init__(
        self,
        loader: PDFLoader | None = None,
        metadata_extractor: LegalMetadataExtractor | None = None,
        structure_extractor: LegalStructureExtractor | None = None,
        chunker: LegalChunker | None = None,
    ) -> None:
        self.loader = loader or PDFLoader()
        self.metadata_extractor = (
            metadata_extractor
            or LegalMetadataExtractor()
        )
        self.structure_extractor = (
            structure_extractor
            or LegalStructureExtractor()
        )
        self.chunker = chunker or LegalChunker()

    def ingest(
        self,
        document: LegalDocument,
    ) -> list[LegalChunk]:
        raw_document = self.loader.load(
            document.source_path
        )

        metadata_document = (
            self.metadata_extractor.extract(
                raw_document
            )
        )

        document.metadata.update(
            metadata_document.metadata
        )

        document.title = (
            document.title
            or metadata_document.title
        )

        document.total_pages = raw_document.total_pages

        units = self.structure_extractor.extract(
            document,
            raw_document,
        )

        return self.chunker.chunk(
            document,
            units,
        )

    def load(
        self,
        source_path: str | Path,
    ) -> RawDocument:
        return self.loader.load(source_path)

    def extract_units(
        self,
        document: LegalDocument,
        raw_document: RawDocument,
    ) -> list[LegalUnit]:
        metadata_document = (
            self.metadata_extractor.extract(
                raw_document
            )
        )

        document.metadata.update(
            metadata_document.metadata
        )

        document.title = (
            document.title
            or metadata_document.title
        )

        document.total_pages = raw_document.total_pages

        return self.structure_extractor.extract(
            document,
            raw_document,
        )

    def chunk_units(
        self,
        document: LegalDocument,
        units: list[LegalUnit],
    ) -> list[LegalChunk]:
        return self.chunker.chunk(
            document,
            units,
        )