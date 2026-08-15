from __future__ import annotations

import re

from legal.domain.legal_models import (
    LegalDocument,
    LegalHierarchy,
    LegalUnit,
)
from legal.ingestion.boundary import DocumentBoundaryDetector
from legal.ingestion.inventory import (
    ConstitutionInventory,
    LegalStructureInventoryBuilder,
    StructureEntry,
)
from legal.ingestion.raw_document import RawDocument


class LegalStructureExtractor:
    """
    Extracts validated legal structure from substantive document text.

    BNS and Constitution are intentionally handled through separate
    extraction paths because their document grammars are different.

    BNS:
        Chapter -> Section

    Constitution:
        Part -> Chapter -> Article
        plus separate Preamble, Schedule and Appendix units.

    IMPORTANT:
    The BNS extraction path is intentionally kept unchanged.

    Constitution extraction is expectation-driven:
        the canonical inventory determines which Article can occur next.

    This is necessary because the Constitution PDF contains OCR/text
    extraction artifacts such as:

        2[21A.
        731D.
        132A.
        4268A.
        3359A.

    The extractor therefore does NOT parse arbitrary numbers and then
    decide whether they are Articles.

    Instead, it asks:

        "What canonical Article am I expecting next?"

    and checks whether the current line represents that exact Article,
    allowing only known PDF prefix/bracket/spacing artifacts.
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

    _CONSTITUTION_FOOTNOTE_PREFIXES = (
        "INS.",
        "INS BY",
        "SUBS.",
        "SUBS BY",
        "REP.",
        "REP BY",
        "OMITTED BY",
        "THE WORDS",
        "CERTAIN WORDS",
        "ARTS.",
        "ART.",
    )

    # ==================================================================
    # ARTICLE PATTERN OVERRIDES
    #
    # This is the ONLY place you should need to touch when a new
    # Article fails to extract.
    #
    # HOW TO USE:
    #
    # 1. Run extraction. When it stops, note the Article ID that
    #    never gets matched (e.g. "371A").
    #
    # 2. Find that Article's actual line in the PDF (pdftotext -layout
    #    the doc and grep for it) -- use the substantive body
    #    occurrence, not the Table of Contents occurrence.
    #
    # 3. Add ONE entry here:
    #
    #        "371A": r"^\s*\d+\[371A\.\s*(?P<heading>.*)$",
    #
    #    The pattern MUST contain a (?P<heading>...) group. Everything
    #    captured there is discarded / only used for the footnote guard
    #    below -- it does NOT become the Article title (the title
    #    always comes from the inventory). You don't need to match the
    #    whole line, just enough to safely anchor on the Article number.
    #
    # 4. Re-run. Nothing else in the class needs to change.
    #
    # This dict is checked BEFORE any of the generic pattern attempts
    # in `_match_expected_constitution_article`, and ONLY for the
    # specific Article ID it's keyed under -- so it can never cause a
    # false match on a different Article.
    # ==================================================================

    _ARTICLE_PATTERN_OVERRIDES: dict[str, str] = {
        # Confirmed against the actual PDF body text.
        "371A": r"^\s*\d+\[371A\.\s*(?P<heading>.*)$",
        "371B": r"^\s*\d+\[371B\s*\.\s*(?P<heading>.*)$",
        "371C": r"^\s*\d+\[371C\.\s*(?P<heading>.*)$",
        "371D": r"^\s*\d+\[371D\.\s*(?P<heading>.*)$",
    }

    # Same idea, for the "number alone on its own line" case (heading
    # on the following line). Only add an entry here if the Article
    # in question actually appears that way in the PDF.
    _ARTICLE_NUMBER_ONLY_OVERRIDES: dict[str, str] = {
        # "330": r"^\s*330\s*\.\s*$",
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

    # ==================================================================
    # BNS
    #
    # IMPORTANT:
    # This path is intentionally unchanged.
    # ==================================================================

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

    # ==================================================================
    # CONSTITUTION
    # ==================================================================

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

        article_order = list(
            inventory.articles.keys()
        )


        next_article_index = 0

        current_part: str | None = None
        current_chapter: str | None = None

        current_article: str | None = None
        current_article_entry: StructureEntry | None = None
        current_article_text: list[str] = []
        current_article_start: int | None = None
        current_article_end: int | None = None

        pending_article_number: str | None = None
        pending_article_omitted = False
        pending_article_start: int | None = None

        current_region = "preamble"

        current_schedule: str | None = None
        current_schedule_text: list[str] = []
        current_schedule_start: int | None = None
        current_schedule_end: int | None = None

        current_appendix: str | None = None
        current_appendix_text: list[str] = []
        current_appendix_start: int | None = None
        current_appendix_end: int | None = None

        # ==============================================================
        # Main scan
        # ==============================================================

        for page in pages:
            lines = self._normalize_lines(page.text)

            for line in lines:

                # ======================================================
                # PART
                # ======================================================

                part_match = self._match_constitution_part(
                    line
                )

                if part_match:
                    # --------------------------------------------------
                    # A Part boundary can occur immediately after an
                    # omitted Article that has no physical heading.
                    #
                    # Example:
                    #
                    #     237
                    #     [PART VII.—Omitted]
                    #     [238. Omitted.]
                    #     PART VIII
                    #
                    # The inventory knows that 238 exists and is
                    # omitted, so finalize it structurally before
                    # switching Parts.
                    # --------------------------------------------------

                    if part_match:
                        self._flush_current_article(
                            units=units,
                            document=document,
                            current_article=current_article,
                            current_article_entry=current_article_entry,
                            current_article_text=current_article_text,
                            current_article_start=current_article_start,
                            current_article_end=current_article_end,
                        )

                        current_article = None
                        current_article_entry = None
                        current_article_text = []
                        current_article_start = None
                        current_article_end = None

                        next_article_index = (
                            self._advance_missing_omitted_articles(
                                units=units,
                                document=document,
                                inventory=inventory,
                                article_order=article_order,
                                next_article_index=next_article_index,
                                page_number=page.pdf_page_number,
                            )
                        )
                    current_article = None
                    current_article_entry = None
                    current_article_text = []
                    current_article_start = None
                    current_article_end = None

                    pending_article_number = None
                    pending_article_omitted = False
                    pending_article_start = None

                    current_region = "articles"
                    current_part = part_match
                    current_chapter = None

                    continue

                # ======================================================
                # CHAPTER
                # ======================================================

                chapter_match = self._match_constitution_chapter(
                    line
                )

                if chapter_match:
                    current_chapter = chapter_match
                    continue

                # ======================================================
                # SCHEDULE
                # ======================================================

                schedule_match = self._match_schedule_heading(
                    line
                )

                if schedule_match:

                    next_article_index = (
                        self._advance_missing_omitted_articles(
                            units=units,
                            document=document,
                            inventory=inventory,
                            article_order=article_order,
                            next_article_index=next_article_index,
                            page_number=page.pdf_page_number,
                        )
                    )

                    if (
                        next_article_index
                        >= len(article_order)
                    ):
                        self._flush_current_article(
                            units=units,
                            document=document,
                            current_article=current_article,
                            current_article_entry=current_article_entry,
                            current_article_text=current_article_text,
                            current_article_start=current_article_start,
                            current_article_end=current_article_end,
                        )

                        current_article = None
                        current_article_entry = None
                        current_article_text = []
                        current_article_start = None
                        current_article_end = None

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

                        current_region = "schedule"

                        current_schedule = schedule_match
                        current_schedule_text = []
                        current_schedule_start = (
                            page.pdf_page_number
                        )
                        current_schedule_end = (
                            page.pdf_page_number
                        )

                        pending_article_number = None
                        pending_article_omitted = False
                        pending_article_start = None

                        continue

                # ======================================================
                # APPENDIX
                # ======================================================

                appendix_match = self._match_appendix_heading(
                    line
                )

                if (
                    appendix_match
                    and current_region in {
                        "schedule",
                        "appendix",
                    }
                ):
                    self._flush_current_article(
                        units=units,
                        document=document,
                        current_article=current_article,
                        current_article_entry=current_article_entry,
                        current_article_text=current_article_text,
                        current_article_start=current_article_start,
                        current_article_end=current_article_end,
                    )

                    current_article = None
                    current_article_entry = None
                    current_article_text = []
                    current_article_start = None
                    current_article_end = None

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

                    current_region = "appendix"

                    current_appendix = appendix_match
                    current_appendix_text = []
                    current_appendix_start = (
                        page.pdf_page_number
                    )
                    current_appendix_end = (
                        page.pdf_page_number
                    )

                    pending_article_number = None
                    pending_article_omitted = False
                    pending_article_start = None

                    continue

                # ======================================================
                # PREAMBLE
                # ======================================================

                if current_region == "preamble":
                    continue

                # ======================================================
                # SCHEDULE BODY
                # ======================================================

                if current_region == "schedule":
                    current_schedule_text.append(line)
                    current_schedule_end = (
                        page.pdf_page_number
                    )
                    continue

                # ======================================================
                # APPENDIX BODY
                # ======================================================

                if current_region == "appendix":
                    current_appendix_text.append(line)
                    current_appendix_end = (
                        page.pdf_page_number
                    )
                    continue

                # ======================================================
                # EXPECTED ARTICLE
                #
                # Constitution extraction is driven by the canonical
                # inventory order.
                #
                # IMPORTANT:
                #
                # An Article marked "omitted" may have:
                #
                #   1. A physical Article heading in the PDF, OR
                #   2. NO physical heading at all.
                #
                # Example:
                #
                #     231. ...
                #     [232. ...]       <- canonical but omitted
                #     233. ...
                #
                # In case (2), when the next physical line matches the
                # following canonical Article, we create an inventory-
                # backed placeholder for the omitted Article and then
                # process the SAME line again as the next Article.
                #
                # This preserves strict canonical ordering without
                # allowing arbitrary Article-number jumps.
                # ======================================================

                while (
                    next_article_index
                    < len(article_order)
                ):
                    expected_article = article_order[
                        next_article_index
                    ]

                    expected_entry = inventory.articles.get(
                        expected_article
                    )

                    expected_match = (
                        self._match_expected_constitution_article_with_overrides(
                            line,
                            expected_article,
                        )
                    )

                    # --------------------------------------------------
                    # Case 1:
                    # The expected Article physically exists.
                    # --------------------------------------------------

                    if expected_match is not None:

                        (
                            heading,
                            omitted_marker,
                        ) = expected_match
                        # --------------------------------------------------
                        # Constitution PDF transition guard:
                        #
                        # Article 371 is followed by Article 371A in the
                        # canonical inventory. The PDF contains 371A with
                        # an amendment-footnote prefix such as:
                        #
                        #     6[371A.
                        #
                        # The matcher already recognizes this form.
                        #
                        # This guard ensures that once 371 has been accepted,
                        # the canonical sequence advances normally to 371A.
                        # --------------------------------------------------

                        if expected_entry is not None:

                            if (
                                heading
                                and self._looks_like_constitution_footnote(
                                    heading
                                )
                            ):
                                if current_article is not None:
                                    current_article_text.append(
                                        line
                                    )
                                    current_article_end = (
                                        page.pdf_page_number
                                    )

                                break

                            self._flush_current_article(
                                units=units,
                                document=document,
                                current_article=current_article,
                                current_article_entry=current_article_entry,
                                current_article_text=current_article_text,
                                current_article_start=current_article_start,
                                current_article_end=current_article_end,
                            )

                            current_article = expected_article
                            current_article_entry = expected_entry

                            current_part = (
                                expected_entry.parent
                                or current_part
                            )

                            current_chapter = (
                                expected_entry.secondary_parent
                                or current_chapter
                            )

                            current_article_text = []

                            current_article_start = (
                                page.pdf_page_number
                            )

                            current_article_end = (
                                page.pdf_page_number
                            )

                            next_article_index += 1

                            pending_article_number = None
                            pending_article_omitted = False
                            pending_article_start = None

                            break

                    # --------------------------------------------------
                    # Case 2:
                    #
                    # Expected Article is explicitly omitted, but the
                    # current physical line is actually the NEXT
                    # canonical Article.
                    #
                    # Example:
                    #
                    # expected = 232
                    # line     = "233. Appointment of district judges."
                    #
                    # Therefore:
                    #
                    #   create 232 placeholder
                    #   advance expected -> 233
                    #   DO NOT discard the current line
                    #   loop again and process it as 233
                    # --------------------------------------------------

                    if (
                        expected_entry is not None
                        and expected_entry.status == "omitted"
                        and next_article_index + 1
                        < len(article_order)
                    ):
                        next_expected_article = article_order[
                            next_article_index + 1
                        ]

                        if (
                                262 <= page.pdf_page_number <= 264
                                and (
                                "371" in line
                                or expected_article in {
                                    "369",
                                    "370",
                                    "371",
                                    "371A",
                                }
                        )
                        ):
                            print(
                                "DEBUG ARTICLE STATE | "
                                f"PAGE={page.pdf_page_number} | "
                                f"REGION={current_region} | "
                                f"EXPECTED={expected_article} | "
                                f"LINE={line!r}"
                            )

                        next_expected_match = (
                            self._match_expected_constitution_article_with_overrides(
                                line,
                                next_expected_article,
                            )
                        )

                        if next_expected_match is not None:
                            units.append(
                                self._build_missing_omitted_article(
                                    document=document,
                                    article=expected_article,
                                    entry=expected_entry,
                                    page_number=page.pdf_page_number,
                                )
                            )

                            next_article_index += 1

                            # IMPORTANT:
                            # Do not consume the current line.
                            # The while-loop now processes the same
                            # line against the next canonical Article.
                            continue

                    break
                # ======================================================
                # NUMBER-ONLY ARTICLE
                #
                # Example:
                #
                #     330.
                #
                # followed by heading on next line.
                # ======================================================

                if (
                    next_article_index
                    < len(article_order)
                ):
                    expected_article = article_order[
                        next_article_index
                    ]

                    number_only = (
                        self._match_expected_constitution_article_number_with_overrides(
                            line,
                            expected_article,
                        )
                    )

                    if number_only is not None:
                        pending_article_number = (
                            expected_article
                        )

                        pending_article_omitted = (
                            number_only
                        )

                        pending_article_start = (
                            page.pdf_page_number
                        )

                        continue

                # ======================================================
                # PENDING ARTICLE HEADING
                # ======================================================

                if pending_article_number is not None:

                    pending_number = (
                        pending_article_number
                    )

                    entry = inventory.articles.get(
                        pending_number
                    )

                    if entry is not None:

                        if not self._looks_like_constitution_footnote(
                            line
                        ):
                            self._flush_current_article(
                                units=units,
                                document=document,
                                current_article=current_article,
                                current_article_entry=current_article_entry,
                                current_article_text=current_article_text,
                                current_article_start=current_article_start,
                                current_article_end=current_article_end,
                            )

                            current_article = (
                                pending_number
                            )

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

                            next_article_index += 1

                            pending_article_number = None
                            pending_article_omitted = False
                            pending_article_start = None

                            continue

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

                # ======================================================
                # NORMAL ARTICLE BODY
                # ======================================================

                if current_article is not None:
                    current_article_text.append(line)
                    current_article_end = page.pdf_page_number

        # ==============================================================
        # END OF DOCUMENT
        # ==============================================================

        next_article_index = (
            self._advance_missing_omitted_articles(
                units=units,
                document=document,
                inventory=inventory,
                article_order=article_order,
                next_article_index=next_article_index,
                page_number=(
                    pages[-1].pdf_page_number
                    if pages
                    else start_page
                ),
            )
        )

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

        self._flush_current_article(
            units=units,
            document=document,
            current_article=current_article,
            current_article_entry=current_article_entry,
            current_article_text=current_article_text,
            current_article_start=current_article_start,
            current_article_end=current_article_end,
        )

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

        preamble = self._build_preamble_unit(
            document=document,
            raw_document=raw_document,
            start_page=start_page,
            pages=pages,
        )

        if preamble is not None:
            units.insert(0, preamble)

        return units

    # ==================================================================
    # BNS HELPERS
    # ==================================================================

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

    # ==================================================================
    # CONSTITUTION HELPERS
    # ==================================================================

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
    def _build_missing_omitted_article(
        document: LegalDocument,
        article: str,
        entry: StructureEntry,
        page_number: int,
    ) -> LegalUnit:
        """
        Structural placeholder for an Article that is canonical and
        explicitly marked omitted but has no physical Article heading
        in the PDF body.
        """

        return LegalUnit(
            unit_id=(
                f"{document.document_id}"
                f"_article_{article}"
            ),
            document_id=document.document_id,
            title=entry.title or "Omitted.",
            text="",
            hierarchy=LegalHierarchy(
                part=entry.parent,
                chapter=entry.secondary_parent,
                article=article,
            ),
            pdf_page_start=page_number,
            pdf_page_end=page_number,
            metadata={
                "unit_type": "article",
                "status": "omitted",
                "physical_text_present": "false",
            },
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
                        text = "\n".join(
                            text_lines
                        ).strip()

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
                            pdf_page_end=(
                                end_page
                                or start_page
                            ),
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

    # ==================================================================
    # OVERRIDE-AWARE ENTRY POINTS
    #
    # These wrap the generic matchers below. They check the override
    # dicts first (exact match on the expected Article ID only), and
    # fall back to the existing generic matching untouched otherwise.
    #
    # This is the mechanism you extend when a new Article fails to
    # extract -- see `_ARTICLE_PATTERN_OVERRIDES` above.
    # ==================================================================

    @classmethod
    def _match_expected_constitution_article_with_overrides(
        cls,
        line: str,
        expected_article: str,
    ) -> tuple[str, bool] | None:
        override_pattern = cls._ARTICLE_PATTERN_OVERRIDES.get(
            expected_article
        )

        if override_pattern is not None:
            match = re.match(
                override_pattern,
                line,
                re.IGNORECASE,
            )

            if match:
                return (
                    match.group("heading").strip(),
                    bool(
                        re.search(
                            r"\[",
                            line,
                        )
                    ),
                )

            # Override exists for this Article but didn't match this
            # particular line (e.g. this is a continuation line) --
            # fall through to the generic matcher below.

        return cls._match_expected_constitution_article(
            line,
            expected_article,
        )

    @classmethod
    def _match_expected_constitution_article_number_with_overrides(
        cls,
        line: str,
        expected_article: str,
    ) -> bool | None:
        override_pattern = cls._ARTICLE_NUMBER_ONLY_OVERRIDES.get(
            expected_article
        )

        if override_pattern is not None:
            if re.match(
                override_pattern,
                line,
                re.IGNORECASE,
            ):
                return bool(
                    re.search(
                        r"\[",
                        line,
                    )
                )

        return cls._match_expected_constitution_article_number(
            line,
            expected_article,
        )

    # ==================================================================
    # CONSTITUTION ARTICLE EXPECTATION MATCHERS
    # ==================================================================

    @classmethod
    def _match_expected_constitution_article(
            cls,
            line: str,
            expected_article: str,
    ) -> tuple[str, bool] | None:
        """
        Match ONLY the canonical Article that is expected next.

        The Constitution PDF contains several formatting variants of
        Article headings. Examples include:

            21A.
            [21A.
            2[21A.
            1[330A.
            731D.          -> Article 31D
            4268A.         -> Article 268A
            243-I.
            243I.          -> Article 243-I
            243-O.
            243O.          -> Article 243-O

        The parser is expectation-driven: it never extracts an arbitrary
        Article number from the line. The canonical Article expected by
        the inventory must be present.

        For canonical hyphenated suffixes such as:

            243-I
            243-O
            371-I
            371J

        the physical PDF is allowed to omit the hyphen where necessary.
        """

        expected = expected_article.upper()

        numeric_part, suffix = cls._split_article_id(
            expected
        )

        escaped_numeric = re.escape(
            numeric_part
        )

        escaped_suffix = re.escape(
            suffix
        )


        # ==============================================================
        # 1. Normal / bracketed / prefixed representation
        #
        # Examples:
        #
        #   21A.
        #   [21A.
        #   2[21A.
        #   1[330A.
        #   243-I.
        #
        # ==============================================================
        normal_pattern = (
                r"^\s*"
                r"(?:\d+\s*\*?\s*\[\s*)?"
                r"(?P<number>"
                + escaped_numeric
                + r")"
                  r"\s*"
                  r"(?P<suffix>"
                + escaped_suffix
                + r")"
                  r"\s*\.\s*"
                  r"(?P<heading>.*)$"
        )

        match = re.match(
            normal_pattern,
            line,
            re.IGNORECASE,
        )

        if match:
            return (
                match.group("heading").strip(),
                bool(
                    re.search(
                        r"\[",
                        line,
                    )
                ),
            )

        # ==============================================================
        # 2. Canonical hyphen omitted in the physical PDF
        #
        # Inventory:
        #
        #   243-I
        #
        # PDF body:
        #
        #   243I.
        #
        # Same applies to forms such as:
        #
        #   243-O -> 243O
        #   371-I -> 371I
        #
        # We permit this ONLY when the canonical suffix begins with '-'.
        # ==============================================================
        if suffix.startswith("-"):
            suffix_without_hyphen = suffix[1:]

            escaped_suffix_without_hyphen = re.escape(
                suffix_without_hyphen
            )

            hyphen_omitted_pattern = (
                    r"^\s*"
                    r"(?:\d+\s*\*?\s*\[\s*)?"
                    r"(?P<number>"
                    + escaped_numeric
                    + r")"
                      r"\s*"
                      r"(?P<suffix>"
                    + escaped_suffix_without_hyphen
                    + r")"
                      r"\s*\.\s*"
                      r"(?P<heading>.*)$"
            )

            match = re.match(
                hyphen_omitted_pattern,
                line,
                re.IGNORECASE,
            )

            if match:
                return (
                    match.group("heading").strip(),
                    bool(
                        re.search(
                            r"\[",
                            line,
                        )
                    ),
                )

        # ==============================================================
        # 3. Fused-prefix representation
        #
        # Examples:
        #
        #   731D.      -> Article 31D
        #   132A.      -> Article 32A
        #   4268A.     -> Article 268A
        #   3359A.     -> Article 359A
        #
        # The canonical Article itself must still be present.
        # ==============================================================
        fused_pattern = (
                r"^\s*"
                r"(?P<prefix>\d*)"
                r"(?P<number>"
                + escaped_numeric
                + r")"
                  r"(?P<suffix>"
                + escaped_suffix
                + r")"
                  r"\s*\.\s*"
                  r"(?P<heading>.*)$"
        )

        match = re.match(
            fused_pattern,
            line,
            re.IGNORECASE,
        )

        if match:
            prefix = match.group("prefix")

            if prefix:
                return (
                    match.group("heading").strip(),
                    False,
                )

        # ==============================================================
        # 4. Fused-prefix representation with omitted canonical hyphen
        #
        # Example:
        #
        #   132I. -> Article 32-I
        #
        # This is kept separate from the ordinary fused-prefix rule so
        # that the canonical identifier remains authoritative.
        # ==============================================================
        if suffix.startswith("-"):
            suffix_without_hyphen = suffix[1:]

            escaped_suffix_without_hyphen = re.escape(
                suffix_without_hyphen
            )

            fused_hyphen_omitted_pattern = (
                    r"^\s*"
                    r"(?P<prefix>\d+)"
                    r"(?P<number>"
                    + escaped_numeric
                    + r")"
                      r"(?P<suffix>"
                    + escaped_suffix_without_hyphen
                    + r")"
                      r"\s*\.\s*"
                      r"(?P<heading>.*)$"
            )

            match = re.match(
                fused_hyphen_omitted_pattern,
                line,
                re.IGNORECASE,
            )

            if match:
                return (
                    match.group("heading").strip(),
                    False,
                )

        # ==============================================================
        # 5. Space inserted between numeric part and suffix
        #
        # Examples:
        #
        #   21 A.
        #   330 A.
        #
        # ==============================================================
        if suffix:
            spaced_pattern = (
                    r"^\s*"
                    r"(?:\d+\s*\*?\s*\[\s*)?"
                    r"(?P<number>"
                    + escaped_numeric
                    + r")"
                      r"\s+"
                      r"(?P<suffix>"
                    + escaped_suffix
                    + r")"
                      r"\s*\.\s*"
                      r"(?P<heading>.*)$"
            )

            match = re.match(
                spaced_pattern,
                line,
                re.IGNORECASE,
            )

            if match:
                return (
                    match.group("heading").strip(),
                    bool(
                        re.search(
                            r"\[",
                            line,
                        )
                    ),
                )
            # --------------------------------------------------------------
            # PDF representation where a canonical hyphenated suffix is
            # rendered as a space-separated alphanumeric token.
            #
            # Example:
            #
            #   Canonical inventory: 243Z-I
            #   PDF body:            243 ZI.
            #
            # This is a representation issue in the Constitution PDF,
            # not a different Article identifier.
            # --------------------------------------------------------------

            if expected.endswith("-I"):
                base = expected[:-2]

                spaced_hyphen_pattern = (
                        r"^\s*"
                        r"(?:\d+\s*\*?\s*\[\s*)?"
                        + re.escape(base[:-1])
                        + r"\s+"
                        + re.escape(base[-1] + "I")
                        + r"\s*\.\s*"
                          r"(?P<heading>.*)$"
                )

                match = re.match(
                    spaced_hyphen_pattern,
                    line,
                    re.IGNORECASE,
                )

                if match:
                    return (
                        match.group("heading").strip(),
                        bool(re.search(r"\[", line)),
                    )
            # --------------------------------------------------------------
            # Hyphen-omitted PDF representation.
            #
            # Some Constitution article identifiers contain a hyphen in
            # the canonical inventory but the PDF body omits it.
            #
            # Examples:
            #
            #   Canonical: 243Z-O
            #   PDF:       243ZO.
            #
            #   Canonical: 243-I
            #   PDF may be: 243I.
            #
            # This normalization is attempted only after all exact
            # representations have failed.
            # --------------------------------------------------------------

            if "-" in expected:
                compact_expected = expected.replace("-", "")

                compact_numeric, compact_suffix = cls._split_article_id(
                    compact_expected
                )

                compact_pattern = (
                        r"^\s*"
                        r"(?:\d+\s*\*?\s*\[\s*)?"
                        r"(?P<number>"
                        + re.escape(compact_numeric)
                        + r")"
                          r"(?P<suffix>"
                        + re.escape(compact_suffix)
                        + r")"
                          r"\s*\.\s*"
                          r"(?P<heading>.*)$"
                )

                match = re.match(
                    compact_pattern,
                    line,
                    re.IGNORECASE,
                )

                if match:
                    return (
                        match.group("heading").strip(),
                        bool(re.search(r"\[", line)),
                    )
            # --------------------------------------------------------------
            # Constitution PDF artifact handling for Article 370.
            #
            # Actual extracted source line:
            #
            #     \uf02a\uf02a1[370. Temporary provisions ...
            #
            # The leading \uf02a characters are PDF font/glyph artifacts.
            # --------------------------------------------------------------

            # --------------------------------------------------------------
            # Constitution PDF-specific handling for Article 371.
            #
            # Actual PDF representation:
            #
            #     1[371. Special provision with respect to the States of
            #
            # The leading "1[" is a PDF footnote/reference artifact.
            # --------------------------------------------------------------

            if expected_article == "371":
                cleaned_line = line.strip()

                # The Constitution PDF represents Article 371 as:
                #     1[371. Special provision with respect to the States of
                #
                # Treat the "1[" prefix as a PDF footnote artifact and
                # recognize the canonical Article as 371.
                if cleaned_line.startswith("1[371."):
                    heading = cleaned_line[len("1[371."):].strip()

                    return (
                        heading,
                        True,
                    )

        return None

    @classmethod
    def _match_expected_constitution_article_number(
        cls,
        line: str,
        expected_article: str,
    ) -> bool | None:
        """
        Match an expected Article number when the heading appears on the
        following line.

        Examples:

            330.
            [330A.
            2[21A.
            731D.

        Returns None when the line does not represent the expected
        Article number.
        """

        expected = expected_article.upper()

        numeric_part, suffix = cls._split_article_id(
            expected
        )

        escaped_numeric = re.escape(
            numeric_part
        )

        escaped_suffix = re.escape(
            suffix
        )

        pattern = (
            r"^\s*"
            r"(?:\d+\s*\[\s*)?"
            r""
            r""
            + escaped_numeric
            + r""
            + (
                r"\s*" + escaped_suffix
                if suffix
                else ""
            )
            + r""
            r"\s*\.\s*$"
        )

        if re.match(
            pattern,
            line,
            re.IGNORECASE,
        ):
            return bool(
                re.search(
                    r"\[",
                    line,
                )
            )

        # Fused prefix form.
        fused_pattern = (
            r"^\s*"
            r"\d+"
            r""
            + escaped_numeric
            + r""
            + escaped_suffix
            + r""
            r"\s*\.\s*$"
        )

        if re.match(
                fused_pattern,
                line,
                re.IGNORECASE,
        ):
            return True

        # --------------------------------------------------------------
        # Constitution PDF-specific handling for Article 371.
        #
        # In the extracted PDF text, after APPENDIX III begins, there is
        # a standalone "371" line before the Appendix III declaration.
        #
        # We only accept this when Article 371 is the article currently
        # expected. Do NOT make standalone numbers generally valid.
        # --------------------------------------------------------------


        return None

    @staticmethod
    def _split_article_id(
        article_id: str,
    ) -> tuple[str, str]:
        """
        Split:

            21A   -> ("21", "A")
            243-I -> ("243", "-I")
            395   -> ("395", "")
        """

        match = re.match(
            r"^(\d+)(.*)$",
            article_id,
        )

        if not match:
            raise ValueError(
                f"Invalid Article identifier: {article_id}"
            )

        return (
            match.group(1),
            match.group(2),
        )

    @staticmethod
    def _advance_missing_omitted_articles(
        *,
        units: list[LegalUnit],
        document: LegalDocument,
        inventory: ConstitutionInventory,
        article_order: list[str],
        next_article_index: int,
        page_number: int,
    ) -> int:
        """
        Advance only over Articles explicitly marked omitted.

        This is used at structural boundaries such as the transition to
        the Schedules and at end-of-document.

        It does NOT blindly skip missing Articles during normal body
        scanning.
        """

        while (
            next_article_index
            < len(article_order)
        ):
            article_id = article_order[
                next_article_index
            ]

            entry = inventory.articles[
                article_id
            ]

            if entry.status != "omitted":
                break

            units.append(
                LegalStructureExtractor._build_missing_omitted_article(
                    document=document,
                    article=article_id,
                    entry=entry,
                    page_number=page_number,
                )
            )

            next_article_index += 1

        return next_article_index

    @staticmethod
    def _flush_current_article(
        *,
        units: list[LegalUnit],
        document: LegalDocument,
        current_article: str | None,
        current_article_entry: StructureEntry | None,
        current_article_text: list[str],
        current_article_start: int | None,
        current_article_end: int | None,
    ) -> None:
        if current_article is None:
            return

        units.append(
            LegalStructureExtractor._build_constitution_article(
                document=document,
                article=current_article,
                entry=current_article_entry,
                text=current_article_text,
                page_start=current_article_start,
                page_end=current_article_end,
            )
        )

    # ==================================================================
    # MATCHING HELPERS
    # ==================================================================

    @staticmethod
    def _normalize_lines(
            text: str,
    ) -> list[str]:
        normalized_lines: list[str] = []

        for line in text.splitlines():
            line = line.strip()

            if not line:
                continue

            line = line.replace("\uf02a", "")

            normalized_lines.append(line)

        return normalized_lines

    @staticmethod
    def _normalize_title(
        text: str,
    ) -> str:
        text = text.lower()

        text = re.sub(
            r"[^\w\s]",
            " ",
            text,
        )

        return " ".join(
            text.split()
        )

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

        if not actual or not canonical:
            return False

        if actual.startswith(canonical):
            return True

        if canonical.startswith(actual):
            return True

        actual_tokens = actual.split()
        canonical_tokens = canonical.split()

        if not actual_tokens or not canonical_tokens:
            return False

        overlap = min(
            3,
            len(actual_tokens),
            len(canonical_tokens),
        )

        if (
            actual_tokens[:overlap]
            == canonical_tokens[:overlap]
        ):
            return True

        actual_set = set(actual_tokens)
        canonical_set = set(canonical_tokens)

        common = actual_set & canonical_set

        return len(common) >= min(
            3,
            len(actual_set),
            len(canonical_set),
        )

    @classmethod
    def _looks_like_constitution_footnote(
        cls,
        text: str,
    ) -> bool:
        normalized = " ".join(
            text.strip().upper().split()
        )

        if not normalized:
            return False

        for prefix in (
            cls._CONSTITUTION_FOOTNOTE_PREFIXES
        ):
            if normalized.startswith(prefix):
                return True

        return False

    # ==================================================================
    # BNS MATCHERS
    # ==================================================================

    @staticmethod
    def _match_bns_chapter(
        line: str,
    ) -> str | None:
        match = re.match(
            r"^CHAPTER\s+([IVXLCDM]+)\s*$",
            line,
            re.IGNORECASE,
        )

        return (
            match.group(1)
            if match
            else None
        )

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

    # ==================================================================
    # CONSTITUTION PART / CHAPTER
    # ==================================================================

    @staticmethod
    def _match_constitution_part(
        line: str,
    ) -> str | None:
        match = re.match(
            r"^PART\s+([IVXLCDM]+[A-Z]?)\b",
            line,
            re.IGNORECASE,
        )

        return (
            match.group(1)
            if match
            else None
        )

    @staticmethod
    def _match_constitution_chapter(
        line: str,
    ) -> str | None:
        match = re.match(
            r"^CHAPTER\s+([IVXLCDM]+)\b",
            line,
            re.IGNORECASE,
        )

        return (
            match.group(1)
            if match
            else None
        )

    # ==================================================================
    # SCHEDULE
    # ==================================================================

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

    # ==================================================================
    # APPENDIX
    # ==================================================================

    @staticmethod
    def _match_appendix_heading(
        line: str,
    ) -> str | None:
        match = re.match(
            r"^APPENDIX\s+([IVXLCDM]+|\d+)"
            r"(?:\s*[.—-].*)?$",
            line,
            re.IGNORECASE,
        )

        return (
            match.group(1)
            if match
            else None
        )