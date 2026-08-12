from dataclasses import dataclass


@dataclass(frozen=True)
class RawPage:
    pdf_page_number: int
    text: str


@dataclass(frozen=True)
class RawDocument:
    source_path: str
    total_pages: int
    pages: list[RawPage]
    metadata: dict[str, str]