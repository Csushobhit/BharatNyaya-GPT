from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from legal.domain.legal_models import (
    LegalChunk,
    LegalDocument,
    LegalUnit,
)


@dataclass(frozen=True)
class ChunkingConfig:
    chunk_size: int = 1800
    min_chunk_size: int = 400
    overlap: int = 200


class LegalChunker:
    def __init__(
        self,
        config: ChunkingConfig | None = None,
    ) -> None:
        self.config = config or ChunkingConfig()

        if self.config.chunk_size <= 0:
            raise ValueError("chunk_size must be positive")

        if self.config.min_chunk_size < 0:
            raise ValueError("min_chunk_size cannot be negative")

        if self.config.overlap < 0:
            raise ValueError("overlap cannot be negative")

        if self.config.overlap >= self.config.chunk_size:
            raise ValueError(
                "overlap must be smaller than chunk_size"
            )

    def chunk(
        self,
        document: LegalDocument,
        units: list[LegalUnit],
    ) -> list[LegalChunk]:
        chunks: list[LegalChunk] = []

        for unit in units:
            if not unit.text.strip():
                continue

            chunks.extend(
                self._chunk_unit(
                    document=document,
                    unit=unit,
                )
            )

        return chunks

    def _chunk_unit(
        self,
        document: LegalDocument,
        unit: LegalUnit,
    ) -> list[LegalChunk]:
        text = self._normalize_text(unit.text)

        if not text:
            return []

        if len(text) <= self.config.chunk_size:
            return [
                self._build_chunk(
                    document=document,
                    unit=unit,
                    text=text,
                    chunk_index=0,
                )
            ]

        segments = self._split_into_segments(text)

        if not segments:
            segments = [text]

        grouped = self._group_segments(segments)

        return [
            self._build_chunk(
                document=document,
                unit=unit,
                text=chunk_text,
                chunk_index=index,
            )
            for index, chunk_text in enumerate(grouped)
        ]

    @staticmethod
    def _normalize_text(text: str) -> str:
        lines = [
            re.sub(r"\s+", " ", line).strip()
            for line in text.splitlines()
        ]

        return "\n".join(
            line
            for line in lines
            if line
        )

    @staticmethod
    def _split_into_segments(text: str) -> list[str]:
        paragraphs = [
            paragraph.strip()
            for paragraph in re.split(
                r"\n{2,}",
                text,
            )
            if paragraph.strip()
        ]

        if len(paragraphs) > 1:
            return paragraphs

        clause_parts = re.split(
            r"(?=\([a-zA-Z0-9ivxIVX]+\))",
            text,
        )

        clause_parts = [
            part.strip()
            for part in clause_parts
            if part.strip()
        ]

        if len(clause_parts) > 1:
            return clause_parts

        sentences = re.split(
            r"(?<=[.!?])\s+",
            text,
        )

        return [
            sentence.strip()
            for sentence in sentences
            if sentence.strip()
        ]

    def _group_segments(
        self,
        segments: list[str],
    ) -> list[str]:
        expanded: list[str] = []

        for segment in segments:
            if len(segment) <= self.config.chunk_size:
                expanded.append(segment)
            else:
                expanded.extend(
                    self._hard_split(segment)
                )

        chunks: list[str] = []
        current: list[str] = []
        current_length = 0

        for segment in expanded:
            if not current:
                current = [segment]
                current_length = len(segment)
                continue

            proposed_length = (
                current_length
                + 1
                + len(segment)
            )

            if proposed_length <= self.config.chunk_size:
                current.append(segment)
                current_length = proposed_length
                continue

            chunk_text = " ".join(current).strip()
            chunks.append(chunk_text)

            overlap_text = self._build_overlap(current)

            if overlap_text:
                current = [overlap_text]
                current_length = len(overlap_text)
            else:
                current = []
                current_length = 0

            if (
                current
                and current_length + 1 + len(segment)
                <= self.config.chunk_size
            ):
                current.append(segment)
                current_length += 1 + len(segment)
            else:
                if current:
                    chunks.append(
                        " ".join(current).strip()
                    )

                current = [segment]
                current_length = len(segment)

        if current:
            chunks.append(
                " ".join(current).strip()
            )

        return self._rebalance_tail(chunks)

    def _hard_split(
        self,
        text: str,
    ) -> list[str]:
        words = text.split()
        chunks: list[str] = []
        current: list[str] = []
        current_length = 0

        for word in words:
            proposed_length = (
                current_length
                + (1 if current else 0)
                + len(word)
            )

            if (
                current
                and proposed_length > self.config.chunk_size
            ):
                chunks.append(
                    " ".join(current)
                )
                current = [word]
                current_length = len(word)
            else:
                current.append(word)
                current_length = proposed_length

        if current:
            chunks.append(
                " ".join(current)
            )

        return chunks

    def _build_overlap(
        self,
        segments: list[str],
    ) -> str:
        if self.config.overlap == 0:
            return ""

        collected: list[str] = []
        length = 0

        for segment in reversed(segments):
            addition = len(segment) + (
                1 if collected else 0
            )

            if length + addition > self.config.overlap:
                break

            collected.insert(0, segment)
            length += addition

        return " ".join(collected)

    def _rebalance_tail(
        self,
        chunks: list[str],
    ) -> list[str]:
        if len(chunks) < 2:
            return chunks

        tail = chunks[-1]

        if len(tail) >= self.config.min_chunk_size:
            return chunks

        previous = chunks[-2]

        words = previous.split()
        tail_words = tail.split()

        while (
            len(" ".join(tail_words)) < self.config.min_chunk_size
            and len(words) > 1
        ):
            tail_words.insert(0, words.pop())

        previous_text = " ".join(words).strip()
        tail_text = " ".join(tail_words).strip()

        if (
            previous_text
            and len(previous_text) <= self.config.chunk_size
            and len(tail_text) <= self.config.chunk_size
        ):
            chunks[-2] = previous_text
            chunks[-1] = tail_text

        return chunks

    def _build_chunk(
        self,
        document: LegalDocument,
        unit: LegalUnit,
        text: str,
        chunk_index: int,
    ) -> LegalChunk:
        chunk_id = self._build_chunk_id(
            document=document,
            unit=unit,
            text=text,
            chunk_index=chunk_index,
        )

        metadata = dict(document.metadata)
        metadata.update(unit.metadata)

        metadata.update(
            {
                "document_type": document.document_type.value,
                "unit_id": unit.unit_id,
                "chunk_index": str(chunk_index),
                "chunk_length": str(len(text)),
            }
        )

        return LegalChunk(
            chunk_id=chunk_id,
            document_id=document.document_id,
            text=text,
            pdf_page_start=unit.pdf_page_start,
            pdf_page_end=unit.pdf_page_end,
            document_page_start=self._document_page(
                unit,
                "start",
            ),
            document_page_end=self._document_page(
                unit,
                "end",
            ),
            hierarchy=unit.hierarchy,
            metadata=metadata,
        )

    @staticmethod
    def _document_page(
        unit: LegalUnit,
        boundary: str,
    ) -> int | None:
        if boundary == "start":
            value = unit.metadata.get(
                "document_page_start"
            )
        else:
            value = unit.metadata.get(
                "document_page_end"
            )

        if value is None:
            return None

        try:
            return int(value)
        except ValueError:
            return None

    @staticmethod
    def _build_chunk_id(
        document: LegalDocument,
        unit: LegalUnit,
        text: str,
        chunk_index: int,
    ) -> str:
        payload = "|".join(
            [
                document.document_id,
                unit.unit_id,
                str(chunk_index),
                text,
            ]
        )

        digest = hashlib.sha256(
            payload.encode("utf-8")
        ).hexdigest()[:16]

        return (
            f"{document.document_id}"
            f":{unit.unit_id}"
            f":{chunk_index}"
            f":{digest}"
        )