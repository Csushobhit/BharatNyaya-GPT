from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class LegalDocumentType(str, Enum):
    ACT = "act"
    CONSTITUTION = "constitution"


@dataclass
class LegalHierarchy:
    part: str | None = None
    chapter: str | None = None
    section: str | None = None
    article: str | None = None
    subsection: str | None = None
    clause: str | None = None
    schedule: str | None = None
    appendix: str | None = None


@dataclass
class LegalDocument:
    document_id: str
    title: str
    document_type: LegalDocumentType
    source_path: str
    total_pages: int
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class LegalUnit:
    unit_id: str
    document_id: str
    title: str
    text: str
    hierarchy: LegalHierarchy
    pdf_page_start: int
    pdf_page_end: int
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class LegalChunk:
    chunk_id: str
    document_id: str
    text: str
    pdf_page_start: int
    pdf_page_end: int
    document_page_start: int | None
    document_page_end: int | None
    hierarchy: LegalHierarchy
    metadata: dict[str, str] = field(default_factory=dict)