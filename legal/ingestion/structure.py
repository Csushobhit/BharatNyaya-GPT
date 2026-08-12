from __future__ import annotations

import re

from legal.domain.legal_models import (
    LegalDocument,
    LegalHierarchy,
    LegalUnit,
)
from legal.ingestion.boundary import DocumentBoundaryDetector
from legal.ingestion.inventory import (
    BNSInventory,
    ConstitutionInventory,
    LegalStructureInventoryBuilder,
    StructureEntry,
)
from legal.ingestion.raw_document import RawDocument


class LegalStructureExtractor:
    """
    Extracts validated legal structure from substantive document text.

    The extractor does not infer legal units from arbitrary numbered
    lines. It validates candidate headings against the canonical
    structural inventory extracted from the document's own contents.
    """

    _SCHEDULE_NAMES = {
        "FIRST": "1",
        "SECOND": "2",
        "THIRD": "3",
        "FOURTH": "4",
        "FIFTH": "5",
        "SIXTH": "6",
        "SEVENTH": "7",
        "EIGHTH": "8",
        "NINTH": "9",
        "TENTH": "10",
        "ELEVENTH": "11",
        "TWELFTH": "12",
    }

    def __init__(self) -> None:
        self._boundary_detector = DocumentBoundaryDetector()
        self._inventory_builder = LegalStructureInventoryBuilder()

    def extract(
        self,
        document: LegalDocument,
        raw_document: RawDocument,
    ) -> list[LegalUnit]:
        document_type = document.document_type.value

        if document_type == "act":
            return self._extract_bns(
                document,
                raw_document,
            )

        if document_type == "constitution":
            return self._extract_constitution(
                document,
                raw_document,
            )

        raise ValueError(
            f"Unsupported document type: {document.document_type}"
        )

    # ------------------------------------------------------------------
    # BNS
    # ------------------------------------------------------------------

    def _extract_bns(
        self,
        document: LegalDocument,
        raw_document: RawDocument,
    ) -> list[LegalUnit]:
        start_page = self._boundary_detector.find_start_page(
            raw_document,
            "act",
        )

        inventory = self._inventory_builder.build_bns(
            raw_document,
            start_page,
        )

        pages = [
            page
            for page in raw_document.pages
            if page.pdf_page_number >= start_page
        ]

        units: list[LegalUnit] = []

        current_chapter: str | None = None
        current_section: str | None = None
        current_entry: StructureEntry | None = None
        current_text: list[str] = []
        current_start_page: int | None = None
        current_end_page: int | None = None

        for page in pages:
            lines = self._normalize_lines(page.text)

            for line in lines:
                if self._is_bns_end_marker(line):
                    if current_section is not None:
                        units.append(
                            self._build_bns_unit(
                                document=document,
                                chapter=current_chapter,
                                section=current_section,
                                entry=current_entry,
                                text=current_text,
                                page_start=current_start_page,
                                page_end=current_end_page,
                            )
                        )

                    return units

                chapter_match = self._match_bns_chapter(line)

                if chapter_match:
                    current_chapter = chapter_match
                    continue

                section_match = self._match_bns_section(line)

                if section_match:
                    section_number, heading = section_match

                    entry = inventory.sections.get(
                        section_number
                    )

                    if (
                        entry is None
                        or not self._heading_matches(
                            heading,
                            entry.title,
                        )
                    ):
                        if current_section is not None:
                            current_text.append(line)
                            current_end_page = (
                                page.pdf_page_number
                            )

                        continue

                    if current_section is not None:
                        units.append(
                            self._build_bns_unit(
                                document=document,
                                chapter=current_chapter,
                                section=current_section,
                                entry=current_entry,
                                text=current_text,
                                page_start=current_start_page,
                                page_end=current_end_page,
                            )
                        )

                    current_section = section_number
                    current_entry = entry
                    current_chapter = (
                        entry.parent or current_chapter
                    )
                    current_text = []
                    current_start_page = (
                        page.pdf_page_number
                    )
                    current_end_page = (
                        page.pdf_page_number
                    )

                    continue

                if current_section is not None:
                    current_text.append(line)
                    current_end_page = page.pdf_page_number

        if current_section is not None:
            units.append(
                self._build_bns_unit(
                    document=document,
                    chapter=current_chapter,
                    section=current_section,
                    entry=current_entry,
                    text=current_text,
                    page_start=current_start_page,
                    page_end=current_end_page,
                )
            )

        return units

    # ------------------------------------------------------------------
    # Constitution
    # ------------------------------------------------------------------

    def _extract_constitution(
            self,
            document: LegalDocument,
            raw_document: RawDocument,
    ) -> list[LegalUnit]:
        start_page = self._boundary_detector.find_start_page(
            raw_document,
            "constitution",
        )

        inventory = (
            self._inventory_builder.build_constitution(
                raw_document,
                start_page,
            )
        )

        pages = [
            page
            for page in raw_document.pages
            if page.pdf_page_number >= start_page
        ]

        units: list[LegalUnit] = []

        # --------------------------------------------------------------
        # Current legal hierarchy
        # --------------------------------------------------------------

        current_part: str | None = None
        current_chapter: str | None = None

        # --------------------------------------------------------------
        # Current article
        # --------------------------------------------------------------

        current_article: str | None = None
        current_article_entry: StructureEntry | None = None
        current_article_text: list[str] = []
        current_article_start: int | None = None
        current_article_end: int | None = None

        # --------------------------------------------------------------
        # Inventory ordering
        #
        # This is important because the Constitution contains many
        # numbered references inside article text. We only accept an
        # article candidate if it occurs after the previous structural
        # article in the canonical inventory.
        # --------------------------------------------------------------

        article_order = list(inventory.articles.keys())

        article_index = {
            article_id: index
            for index, article_id in enumerate(article_order)
        }

        last_article_index = -1

        # --------------------------------------------------------------
        # Pending article number
        #
        # Handles PDF layouts such as:
        #
        #     330.
        #     Reservation of seats...
        #
        # instead of:
        #
        #     330. Reservation of seats...
        # --------------------------------------------------------------

        pending_article_number: str | None = None
        pending_article_omitted = False
        pending_article_start: int | None = None

        # --------------------------------------------------------------
        # Document region
        # --------------------------------------------------------------

        current_region: str = "preamble"

        # --------------------------------------------------------------
        # Schedule
        # --------------------------------------------------------------

        current_schedule: str | None = None
        current_schedule_text: list[str] = []
        current_schedule_start: int | None = None
        current_schedule_end: int | None = None

        # --------------------------------------------------------------
        # Appendix
        # --------------------------------------------------------------

        current_appendix: str | None = None
        current_appendix_text: list[str] = []
        current_appendix_start: int | None = None
        current_appendix_end: int | None = None

        # ==============================================================
        # Main document scan
        # ==============================================================

        for page in pages:
            lines = self._normalize_lines(page.text)

            for line in lines:

                # ------------------------------------------------------
                # PART
                # ------------------------------------------------------

                part_match = self._match_constitution_part(line)

                if part_match:
                    # Finalize previous article before changing Part.
                    if current_article is not None:
                        units.append(
                            self._build_constitution_article(
                                document=document,
                                article=current_article,
                                entry=current_article_entry,
                                text=current_article_text,
                                page_start=current_article_start,
                                page_end=current_article_end,
                            )
                        )

                        current_article = None
                        current_article_entry = None
                        current_article_text = []
                        current_article_start = None
                        current_article_end = None

                    # A pending article number cannot cross a Part
                    # boundary.
                    pending_article_number = None
                    pending_article_omitted = False
                    pending_article_start = None

                    current_region = "articles"
                    current_part = part_match
                    current_chapter = None

                    continue

                # ------------------------------------------------------
                # CHAPTER
                # ------------------------------------------------------

                chapter_match = self._match_constitution_chapter(line)

                if chapter_match:
                    current_chapter = chapter_match
                    continue

                # ------------------------------------------------------
                # SCHEDULE
                # ------------------------------------------------------

                schedule_match = self._match_schedule_heading(line)

                if schedule_match:

                    # Finalize current article.
                    if current_article is not None:
                        units.append(
                            self._build_constitution_article(
                                document=document,
                                article=current_article,
                                entry=current_article_entry,
                                text=current_article_text,
                                page_start=current_article_start,
                                page_end=current_article_end,
                            )
                        )

                        current_article = None
                        current_article_entry = None
                        current_article_text = []
                        current_article_start = None
                        current_article_end = None

                    # Finalize previous schedule.
                    if current_schedule is not None:
                        units.append(
                            self._build_schedule_unit(
                                document=document,
                                schedule=current_schedule,
                                text=current_schedule_text,
                                page_start=current_schedule_start,
                                page_end=current_schedule_end,
                            )
                        )

                    pending_article_number = None
                    pending_article_omitted = False
                    pending_article_start = None

                    current_region = "schedule"

                    current_schedule = schedule_match
                    current_schedule_text = []
                    current_schedule_start = (
                        page.pdf_page_number
                    )
                    current_schedule_end = (
                        page.pdf_page_number
                    )

                    continue

                # ------------------------------------------------------
                # APPENDIX
                # ------------------------------------------------------

                appendix_match = self._match_appendix_heading(line)

                if appendix_match:

                    # Finalize current article.
                    if current_article is not None:
                        units.append(
                            self._build_constitution_article(
                                document=document,
                                article=current_article,
                                entry=current_article_entry,
                                text=current_article_text,
                                page_start=current_article_start,
                                page_end=current_article_end,
                            )
                        )

                        current_article = None
                        current_article_entry = None
                        current_article_text = []
                        current_article_start = None
                        current_article_end = None

                    # Finalize current schedule.
                    if current_schedule is not None:
                        units.append(
                            self._build_schedule_unit(
                                document=document,
                                schedule=current_schedule,
                                text=current_schedule_text,
                                page_start=current_schedule_start,
                                page_end=current_schedule_end,
                            )
                        )

                        current_schedule = None
                        current_schedule_text = []
                        current_schedule_start = None
                        current_schedule_end = None

                    # Finalize previous appendix.
                    if current_appendix is not None:
                        units.append(
                            self._build_appendix_unit(
                                document=document,
                                appendix=current_appendix,
                                text=current_appendix_text,
                                page_start=current_appendix_start,
                                page_end=current_appendix_end,
                            )
                        )

                    pending_article_number = None
                    pending_article_omitted = False
                    pending_article_start = None

                    current_region = "appendix"

                    current_appendix = appendix_match
                    current_appendix_text = []
                    current_appendix_start = (
                        page.pdf_page_number
                    )
                    current_appendix_end = (
                        page.pdf_page_number
                    )

                    continue

                # ------------------------------------------------------
                # PREAMBLE
                # ------------------------------------------------------

                if current_region == "preamble":
                    continue

                # ------------------------------------------------------
                # SCHEDULE BODY
                # ------------------------------------------------------

                if current_region == "schedule":
                    current_schedule_text.append(line)
                    current_schedule_end = (
                        page.pdf_page_number
                    )
                    continue

                # ------------------------------------------------------
                # APPENDIX BODY
                # ------------------------------------------------------

                if current_region == "appendix":
                    current_appendix_text.append(line)
                    current_appendix_end = (
                        page.pdf_page_number
                    )
                    continue

                # ======================================================
                # ARTICLE DETECTION
                # ======================================================

                # ------------------------------------------------------
                # CASE 1
                #
                # Article number and heading occur on the same line.
                #
                # Example:
                #
                # 1. Name and territory of the Union.
                #
                # Also handles omitted notation:
                #
                # [31. Compulsory acquisition...
                # ------------------------------------------------------

                article_match = (
                    self._match_constitution_article(line)
                )

                if article_match:
                    article_number, heading, omitted = (
                        article_match
                    )

                    entry = inventory.articles.get(
                        article_number
                    )

                    candidate_index = article_index.get(
                        article_number
                    )

                    valid_candidate = (
                            entry is not None
                            and candidate_index is not None
                            and candidate_index > last_article_index
                    )

                    if valid_candidate:

                        heading_valid = (
                                not heading
                                or not entry.title
                                or self._heading_matches(
                            heading,
                            entry.title,
                        )
                        )
                        if heading_valid:

                            # Finalize previous article.
                            if current_article is not None:
                                units.append(
                                    self._build_constitution_article(
                                        document=document,
                                        article=current_article,
                                        entry=current_article_entry,
                                        text=current_article_text,
                                        page_start=current_article_start,
                                        page_end=current_article_end,
                                    )
                                )

                            current_article = article_number
                            current_article_entry = entry

                            current_part = (
                                    entry.parent
                                    or current_part
                            )

                            current_chapter = (
                                    entry.secondary_parent
                                    or current_chapter
                            )

                            current_article_text = []

                            current_article_start = (
                                page.pdf_page_number
                            )

                            current_article_end = (
                                page.pdf_page_number
                            )

                            last_article_index = (
                                candidate_index
                            )

                            continue

                # ------------------------------------------------------
                # CASE 2
                #
                # Article number is alone on the line.
                #
                # Example:
                #
                # 330.
                #
                # followed by:
                #
                # Reservation of seats...
                # ------------------------------------------------------

                number_only_match = (
                    self._match_constitution_article_number(
                        line
                    )
                )

                if number_only_match:

                    article_number, omitted = (
                        number_only_match
                    )

                    entry = inventory.articles.get(
                        article_number
                    )

                    candidate_index = article_index.get(
                        article_number
                    )

                    valid_candidate = (
                            entry is not None
                            and candidate_index is not None
                            and candidate_index > last_article_index
                    )

                    if valid_candidate:
                        pending_article_number = (
                            article_number
                        )

                        pending_article_omitted = omitted

                        pending_article_start = (
                            page.pdf_page_number
                        )

                        continue

                # ------------------------------------------------------
                # CASE 3
                #
                # Previous line contained only an article number.
                # This line should contain its heading.
                # ------------------------------------------------------

                if pending_article_number is not None:

                    pending_number = (
                        pending_article_number
                    )

                    entry = inventory.articles.get(
                        pending_number
                    )

                    if entry is not None:

                        heading_valid = (
                                not line
                                or not entry.title
                                or self._heading_matches(
                            line,
                            entry.title,
                        )
                        )

                        if heading_valid:

                            # Finalize previous article.
                            if current_article is not None:
                                units.append(
                                    self._build_constitution_article(
                                        document=document,
                                        article=current_article,
                                        entry=current_article_entry,
                                        text=current_article_text,
                                        page_start=current_article_start,
                                        page_end=current_article_end,
                                    )
                                )

                            current_article = pending_number
                            current_article_entry = entry

                            current_part = (
                                    entry.parent
                                    or current_part
                            )

                            current_chapter = (
                                    entry.secondary_parent
                                    or current_chapter
                            )

                            current_article_text = []

                            current_article_start = (
                                    pending_article_start
                                    or page.pdf_page_number
                            )

                            current_article_end = (
                                page.pdf_page_number
                            )

                            last_article_index = (
                                article_index[pending_number]
                            )

                            pending_article_number = None
                            pending_article_omitted = False
                            pending_article_start = None

                            continue

                    # The pending number was not actually an article
                    # heading. Preserve it as ordinary article text.
                    if current_article is not None:
                        current_article_text.append(
                            f"{pending_number}."
                        )

                        current_article_end = (
                            page.pdf_page_number
                        )

                    pending_article_number = None
                    pending_article_omitted = False
                    pending_article_start = None

                # ------------------------------------------------------
                # NORMAL ARTICLE BODY
                # ------------------------------------------------------

                if current_article is not None:
                    current_article_text.append(line)
                    current_article_end = (
                        page.pdf_page_number
                    )

        # ==============================================================
        # End-of-document finalization
        # ==============================================================

        # If a number was pending at EOF, preserve it.
        if pending_article_number is not None:
            if current_article is not None:
                current_article_text.append(
                    f"{pending_article_number}."
                )

                current_article_end = (
                        pending_article_start
                        or current_article_end
                )

            pending_article_number = None
            pending_article_omitted = False
            pending_article_start = None

        # --------------------------------------------------------------
        # Final article
        # --------------------------------------------------------------

        if current_article is not None:
            units.append(
                self._build_constitution_article(
                    document=document,
                    article=current_article,
                    entry=current_article_entry,
                    text=current_article_text,
                    page_start=current_article_start,
                    page_end=current_article_end,
                )
            )

        # --------------------------------------------------------------
        # Final schedule
        # --------------------------------------------------------------

        if current_schedule is not None:
            units.append(
                self._build_schedule_unit(
                    document=document,
                    schedule=current_schedule,
                    text=current_schedule_text,
                    page_start=current_schedule_start,
                    page_end=current_schedule_end,
                )
            )

        # --------------------------------------------------------------
        # Final appendix
        # --------------------------------------------------------------

        if current_appendix is not None:
            units.append(
                self._build_appendix_unit(
                    document=document,
                    appendix=current_appendix,
                    text=current_appendix_text,
                    page_start=current_appendix_start,
                    page_end=current_appendix_end,
                )
            )

        # --------------------------------------------------------------
        # Preamble
        # --------------------------------------------------------------

        preamble = self._build_preamble_unit(
            document=document,
            raw_document=raw_document,
            start_page=start_page,
            pages=pages,
        )

        if preamble is not None:
            units.insert(0, preamble)

        return units

    # ------------------------------------------------------------------
    # BNS helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_bns_unit(
        document: LegalDocument,
        chapter: str | None,
        section: str,
        entry: StructureEntry | None,
        text: list[str],
        page_start: int | None,
        page_end: int | None,
    ) -> LegalUnit:
        return LegalUnit(
            unit_id=(
                f"{document.document_id}"
                f"_section_{section}"
            ),
            document_id=document.document_id,
            title=(
                entry.title
                if entry is not None
                else ""
            ),
            text="\n".join(text).strip(),
            hierarchy=LegalHierarchy(
                chapter=(
                    entry.parent
                    if entry is not None and entry.parent
                    else chapter
                ),
                section=section,
            ),
            pdf_page_start=page_start or 0,
            pdf_page_end=page_end or page_start or 0,
            metadata={
                "unit_type": "section",
                "status": "active",
            },
        )

    # ------------------------------------------------------------------
    # Constitution helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_constitution_article(
        document: LegalDocument,
        article: str,
        entry: StructureEntry | None,
        text: list[str],
        page_start: int | None,
        page_end: int | None,
    ) -> LegalUnit:
        metadata = {
            "unit_type": "article",
            "status": (
                entry.status
                if entry is not None
                else "active"
            ),
        }

        return LegalUnit(
            unit_id=(
                f"{document.document_id}"
                f"_article_{article}"
            ),
            document_id=document.document_id,
            title=(
                entry.title
                if entry is not None
                else ""
            ),
            text="\n".join(text).strip(),
            hierarchy=LegalHierarchy(
                part=(
                    entry.parent
                    if entry is not None
                    else None
                ),
                chapter=(
                    entry.secondary_parent
                    if entry is not None
                    else None
                ),
                article=article,
            ),
            pdf_page_start=page_start or 0,
            pdf_page_end=page_end or page_start or 0,
            metadata=metadata,
        )

    @staticmethod
    def _build_schedule_unit(
        document: LegalDocument,
        schedule: str,
        text: list[str],
        page_start: int | None,
        page_end: int | None,
    ) -> LegalUnit:
        return LegalUnit(
            unit_id=(
                f"{document.document_id}"
                f"_schedule_{schedule}"
            ),
            document_id=document.document_id,
            title=f"{schedule} Schedule",
            text="\n".join(text).strip(),
            hierarchy=LegalHierarchy(
                schedule=schedule,
            ),
            pdf_page_start=page_start or 0,
            pdf_page_end=page_end or page_start or 0,
            metadata={
                "unit_type": "schedule",
                "status": "active",
            },
        )

    @staticmethod
    def _build_appendix_unit(
        document: LegalDocument,
        appendix: str,
        text: list[str],
        page_start: int | None,
        page_end: int | None,
    ) -> LegalUnit:
        return LegalUnit(
            unit_id=(
                f"{document.document_id}"
                f"_appendix_{appendix}"
            ),
            document_id=document.document_id,
            title=f"Appendix {appendix}",
            text="\n".join(text).strip(),
            hierarchy=LegalHierarchy(
                appendix=appendix,
            ),
            pdf_page_start=page_start or 0,
            pdf_page_end=page_end or page_start or 0,
            metadata={
                "unit_type": "appendix",
                "status": "reference",
            },
        )

    @staticmethod
    def _build_preamble_unit(
        document: LegalDocument,
        raw_document: RawDocument,
        start_page: int,
        pages: list,
    ) -> LegalUnit | None:
        text_lines: list[str] = []
        start_found = False
        end_page: int | None = None

        for page in pages:
            for line in LegalStructureExtractor._normalize_lines(
                page.text
            ):
                if line.upper() == "PREAMBLE":
                    start_found = True

                if start_found:
                    if LegalStructureExtractor._match_constitution_part(
                        line
                    ):
                        text = "\n".join(text_lines).strip()

                        if not text:
                            return None

                        return LegalUnit(
                            unit_id=(
                                f"{document.document_id}"
                                "_preamble"
                            ),
                            document_id=document.document_id,
                            title="Preamble",
                            text=text,
                            hierarchy=LegalHierarchy(),
                            pdf_page_start=start_page,
                            pdf_page_end=end_page or start_page,
                            metadata={
                                "unit_type": "preamble",
                                "status": "active",
                            },
                        )

                    text_lines.append(line)
                    end_page = page.pdf_page_number

        if not text_lines:
            return None

        return LegalUnit(
            unit_id=(
                f"{document.document_id}"
                "_preamble"
            ),
            document_id=document.document_id,
            title="Preamble",
            text="\n".join(text_lines).strip(),
            hierarchy=LegalHierarchy(),
            pdf_page_start=start_page,
            pdf_page_end=end_page or start_page,
            metadata={
                "unit_type": "preamble",
                "status": "active",
            },
        )

    # ------------------------------------------------------------------
    # Matching helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_lines(text: str) -> list[str]:
        return [
            line.strip()
            for line in text.splitlines()
            if line.strip()
        ]

    @staticmethod
    def _normalize_title(text: str) -> str:
        text = text.lower()

        text = re.sub(
            r"[^\w\s]",
            " ",
            text,
        )

        return " ".join(text.split())

    @classmethod
    def _heading_matches(
            cls,
            actual_heading: str,
            canonical_title: str,
    ) -> bool:


        actual = cls._normalize_title(
            actual_heading
        )

        canonical = cls._normalize_title(
            canonical_title
        )

        if not canonical:
            return True

        if not actual:
            return False

        actual_tokens = actual.split()
        canonical_tokens = canonical.split()


        if actual.startswith(canonical):
            return True

        if canonical.startswith(actual):
            return True


        overlap = min(
            3,
            len(actual_tokens),
            len(canonical_tokens),
        )

        if overlap == 0:
            return False

        actual_prefix = actual_tokens[:overlap]
        canonical_prefix = canonical_tokens[:overlap]

        if actual_prefix == canonical_prefix:
            return True

        actual_set = set(actual_tokens)
        canonical_set = set(canonical_tokens)

        common = actual_set & canonical_set

        return len(common) >= min(
            3,
            len(actual_set),
            len(canonical_set),
        )

    @staticmethod
    def _match_bns_chapter(
        line: str,
    ) -> str | None:
        match = re.match(
            r"^CHAPTER\s+([IVXLCDM]+)\s*$",
            line,
            re.IGNORECASE,
        )

        return match.group(1) if match else None

    @staticmethod
    def _match_bns_section(
        line: str,
    ) -> tuple[str, str] | None:
        match = re.match(
            r"^(\d+)\s*(?:\.|[-–—])\s*(.+)$",
            line,
        )

        if not match:
            return None

        return (
            match.group(1),
            match.group(2).strip(),
        )

    @staticmethod
    def _is_bns_end_marker(
        line: str,
    ) -> bool:
        return (
            line.upper()
            == "STATEMENT OF OBJECTS AND REASONS"
        )

    @staticmethod
    def _match_constitution_part(
        line: str,
    ) -> str | None:
        match = re.match(
            r"^PART\s+([IVXLCDM]+[A-Z]?)\b",
            line,
            re.IGNORECASE,
        )

        return match.group(1) if match else None

    @staticmethod
    def _match_constitution_chapter(
        line: str,
    ) -> str | None:
        match = re.match(
            r"^CHAPTER\s+([IVXLCDM]+)\b",
            line,
            re.IGNORECASE,
        )

        return match.group(1) if match else None

    @staticmethod
    def _match_constitution_article(
            line: str,
    ) -> tuple[str, str, bool] | None:
        match = re.match(
            r"^\s*(?:\d+\s*)?(\[?)\s*"
            r"(\d+[A-Z]*(?:-[A-Z]+)?)\s*\.\s*(.*)$",
            line,
        )

        if not match:
            return None

        return (
            match.group(2),
            match.group(3).strip(),
            bool(match.group(1)),
        )

    @staticmethod
    def _match_constitution_article_number(
            line: str,
    ) -> tuple[str, bool] | None:
        match = re.match(
            r"^\s*(?:\d+\s*)?(\[?)\s*"
        r"(\d+[A-Z]*(?:-[A-Z]+)?)\s*\.\s*$",
            line,
        )

        if not match:
            return None

        return (
            match.group(2),
            bool(match.group(1)),
        )

    @classmethod
    def _match_schedule_heading(
        cls,
        line: str,
    ) -> str | None:
        match = re.match(
            r"^(?:THE\s+)?"
            r"(FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|"
            r"SEVENTH|EIGHTH|NINTH|TENTH|ELEVENTH|TWELFTH)"
            r"\s+SCHEDULE$",
            line,
            re.IGNORECASE,
        )

        if not match:
            return None

        return cls._SCHEDULE_NAMES[
            match.group(1).upper()
        ]

    @staticmethod
    def _match_appendix_heading(
        line: str,
    ) -> str | None:
        match = re.match(
            r"^APPENDIX\s+([IVXLCDM]+|\d+)\s*$",
            line,
            re.IGNORECASE,
        )

        return (
            match.group(1)
            if match
            else None
        )