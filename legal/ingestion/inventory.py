from __future__ import annotations

import re
from dataclasses import dataclass

from legal.ingestion.raw_document import RawDocument


@dataclass(frozen=True)
class StructureEntry:
    """Canonical structural entry extracted from document contents."""

    identifier: str
    title: str
    parent: str | None = None
    secondary_parent: str | None = None
    status: str = "active"


@dataclass(frozen=True)
class BNSInventory:
    chapters: dict[str, str]
    sections: dict[str, StructureEntry]


@dataclass(frozen=True)
class ConstitutionInventory:
    parts: dict[str, str]
    chapters: dict[str, str]
    articles: dict[str, StructureEntry]


class LegalStructureInventoryBuilder:
    """
    Builds the canonical legal structure from the Contents section.

    The inventory describes what legal units are expected to exist.

    It does NOT extract the substantive legal text itself.

    BNS:
        chapters -> sections

    Constitution:
        parts -> chapters -> articles
    """

    # ================================================================
    # BNS
    # ================================================================

    def build_bns(
        self,
        raw_document: RawDocument,
        substantive_start_page: int,
    ) -> BNSInventory:
        chapters: dict[str, str] = {}
        sections: dict[str, StructureEntry] = {}

        current_chapter: str | None = None
        pending_chapter_title = False

        for page in raw_document.pages:
            # The Arrangement of Sections is before substantive text.
            if page.pdf_page_number >= substantive_start_page:
                break

            lines = self._normalize_lines(page.text)

            for line in lines:
                # ----------------------------------------------------
                # CHAPTER
                # ----------------------------------------------------

                chapter_match = self._match_bns_chapter(line)

                if chapter_match:
                    current_chapter = chapter_match
                    pending_chapter_title = True
                    continue

                # ----------------------------------------------------
                # SECTION
                # ----------------------------------------------------

                section_match = self._match_bns_section(line)

                if section_match:
                    identifier, title = section_match

                    sections[identifier] = StructureEntry(
                        identifier=identifier,
                        title=title,
                        parent=current_chapter,
                    )

                    pending_chapter_title = False
                    continue

                # ----------------------------------------------------
                # CHAPTER TITLE
                # ----------------------------------------------------

                if (
                    pending_chapter_title
                    and current_chapter is not None
                    and line.upper() != "SECTIONS"
                ):
                    chapters[current_chapter] = line
                    pending_chapter_title = False

        if not sections:
            raise ValueError(
                "Unable to build BNS structural inventory."
            )

        return BNSInventory(
            chapters=chapters,
            sections=sections,
        )

    # ================================================================
    # CONSTITUTION
    # ================================================================

    def build_constitution(
        self,
        raw_document: RawDocument,
        substantive_start_page: int,
    ) -> ConstitutionInventory:
        """
        Build the Constitution inventory from its Contents.

        The Constitution Contents has several PDF extraction quirks:

        1. Article number and title may be on different lines.

            302.
            Power of Parliament to impose restrictions...

        2. Article identifiers can contain alphabetic suffixes.

            21A
            330A
            338B
            371D

        3. Some identifiers contain a hyphen.

            243-I
            243-O
            371-I

        4. Omitted Articles are enclosed in square brackets.

            [238.
            Omitted.]

        5. Multiple structural entries can occur close together.

        6. Titles may wrap over several PDF lines.

        7. Schedules begin after Article 395 and must not become
           Articles.
        """

        parts: dict[str, str] = {}
        chapters: dict[str, str] = {}
        articles: dict[str, StructureEntry] = {}

        current_part: str | None = None
        current_chapter: str | None = None

        pending_part_title = False
        pending_chapter_title = False

        current_article_id: str | None = None
        current_article_title_lines: list[str] = []
        current_article_status = "active"

        schedules_started = False

        for page in raw_document.pages:
            # Contents ends before substantive legal text.
            if page.pdf_page_number >= substantive_start_page:
                break

            lines = self._normalize_lines(page.text)

            for line in lines:
                # ====================================================
                # SCHEDULES
                # ====================================================

                if self._is_schedule_boundary(line):
                    self._commit_article(
                        articles=articles,
                        article_id=current_article_id,
                        title_lines=current_article_title_lines,
                        parent=current_part,
                        secondary_parent=current_chapter,
                        status=current_article_status,
                    )

                    current_article_id = None
                    current_article_title_lines = []
                    current_article_status = "active"

                    schedules_started = True
                    break

                if schedules_started:
                    break

                # ====================================================
                # PART
                # ====================================================

                part_match = self._match_constitution_part(line)

                if part_match:
                    self._commit_article(
                        articles=articles,
                        article_id=current_article_id,
                        title_lines=current_article_title_lines,
                        parent=current_part,
                        secondary_parent=current_chapter,
                        status=current_article_status,
                    )

                    current_article_id = None
                    current_article_title_lines = []
                    current_article_status = "active"

                    current_part = part_match
                    current_chapter = None

                    pending_part_title = True
                    pending_chapter_title = False

                    continue

                # ====================================================
                # CHAPTER
                # ====================================================

                chapter_match = self._match_constitution_chapter(line)

                if chapter_match:
                    self._commit_article(
                        articles=articles,
                        article_id=current_article_id,
                        title_lines=current_article_title_lines,
                        parent=current_part,
                        secondary_parent=current_chapter,
                        status=current_article_status,
                    )

                    current_article_id = None
                    current_article_title_lines = []
                    current_article_status = "active"

                    chapter_id, chapter_title = chapter_match

                    current_chapter = chapter_id

                    if chapter_title:
                        chapters[
                            self._chapter_key(
                                current_part,
                                current_chapter,
                            )
                        ] = chapter_title

                        pending_chapter_title = False
                    else:
                        pending_chapter_title = True

                    pending_part_title = False

                    continue

                # ====================================================
                # ARTICLE START
                # ====================================================

                article_matches = self._find_article_starts(line)

                if article_matches:
                    for match in article_matches:
                        # Finish the previous article before starting
                        # the next one.
                        self._commit_article(
                            articles=articles,
                            article_id=current_article_id,
                            title_lines=current_article_title_lines,
                            parent=current_part,
                            secondary_parent=current_chapter,
                            status=current_article_status,
                        )

                        current_article_id = match["identifier"]

                        current_article_title_lines = []

                        current_article_status = match["status"]

                        inline_title = match["title"]

                        if inline_title:
                            current_article_title_lines.append(
                                inline_title
                            )

                    pending_part_title = False
                    pending_chapter_title = False

                    continue

                # ====================================================
                # ARTICLE TITLE CONTINUATION
                # ====================================================

                if current_article_id is not None:
                    # IMPORTANT:
                    #
                    # Do not try to classify title lines as
                    # "subheadings". The Contents contains legitimate
                    # article titles that are short and do not end
                    # with punctuation.
                    #
                    # Example:
                    #
                    # 234.
                    # Recruitment of persons other than district
                    # judges to the judicial service.
                    #
                    current_article_title_lines.append(line)
                    continue

                # ====================================================
                # PART TITLE
                # ====================================================

                if pending_part_title and current_part is not None:
                    if not self._is_structural_noise(line):
                        parts[current_part] = line
                        pending_part_title = False

                    continue

                # ====================================================
                # CHAPTER TITLE
                # ====================================================

                if (
                    pending_chapter_title
                    and current_chapter is not None
                ):
                    if not self._is_structural_noise(line):
                        chapters[
                            self._chapter_key(
                                current_part,
                                current_chapter,
                            )
                        ] = line

                        pending_chapter_title = False

                    continue

            if schedules_started:
                break

        # ============================================================
        # FINAL ARTICLE
        # ============================================================

        self._commit_article(
            articles=articles,
            article_id=current_article_id,
            title_lines=current_article_title_lines,
            parent=current_part,
            secondary_parent=current_chapter,
            status=current_article_status,
        )

        if not articles:
            raise ValueError(
                "Unable to build Constitution structural inventory."
            )

        return ConstitutionInventory(
            parts=parts,
            chapters=chapters,
            articles=articles,
        )

    # ================================================================
    # ARTICLE COMMIT
    # ================================================================

    @staticmethod
    def _commit_article(
        *,
        articles: dict[str, StructureEntry],
        article_id: str | None,
        title_lines: list[str],
        parent: str | None,
        secondary_parent: str | None,
        status: str,
    ) -> None:
        """
        Store the currently accumulated Article.

        Article titles can span multiple Contents lines, so they are
        joined here rather than at the point where they are detected.
        """

        if article_id is None:
            return

        title = LegalStructureInventoryBuilder._join_title_lines(
            title_lines
        )

        if not title:
            if status == "omitted":
                title = "Omitted."
            else:
                # We still want an inventory entry for an active
                # Article whose title could not be extracted.
                title = ""

        articles[article_id] = StructureEntry(
            identifier=article_id,
            title=title,
            parent=parent,
            secondary_parent=secondary_parent,
            status=status,
        )

    # ================================================================
    # NORMALIZATION
    # ================================================================

    @staticmethod
    def _normalize_lines(
        text: str,
    ) -> list[str]:
        """
        Normalize PDF text into non-empty logical lines.

        Do not aggressively join lines here.

        Line boundaries are important because Article numbers and
        Article titles are frequently separated by PDF extraction.
        """

        normalized: list[str] = []

        for line in text.splitlines():
            line = line.strip()

            if not line:
                continue

            # Collapse repeated whitespace but preserve the fact that
            # this is a separate logical line.
            line = re.sub(
                r"\s+",
                " ",
                line,
            )

            normalized.append(line)

        return normalized

    @staticmethod
    def _join_title_lines(
        lines: list[str],
    ) -> str:
        """
        Join wrapped Contents lines into one Article title.
        """

        if not lines:
            return ""

        text = " ".join(
            line.strip()
            for line in lines
            if line.strip()
        )

        text = re.sub(
            r"\s+",
            " ",
            text,
        ).strip()

        # Remove whitespace before normal punctuation introduced by
        # PDF extraction.
        text = re.sub(
            r"\s+([,.;:])",
            r"\1",
            text,
        )

        return text

    # ================================================================
    # BNS CHAPTER
    # ================================================================

    @staticmethod
    def _match_bns_chapter(
        line: str,
    ) -> str | None:
        match = re.fullmatch(
            r"CHAPTER\s+([IVXLCDM]+)",
            line,
            re.IGNORECASE,
        )

        return (
            match.group(1).upper()
            if match
            else None
        )

    # ================================================================
    # BNS SECTION
    # ================================================================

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


    # ================================================================
    # CONSTITUTION PART
    # ================================================================

    @staticmethod
    def _match_constitution_part(
        line: str,
    ) -> str | None:
        """
        Match:

            PART I
            PART IVA
            PART XIVA
            PART XXII
        """

        match = re.fullmatch(
            r"PART\s+([IVXLCDM]+[A-Z]?)",
            line,
            re.IGNORECASE,
        )

        if not match:
            return None

        return match.group(1).upper()

    # ================================================================
    # CONSTITUTION CHAPTER
    # ================================================================

    @staticmethod
    def _match_constitution_chapter(
        line: str,
    ) -> tuple[str, str] | None:
        """
        Match chapter headings such as:

            CHAPTER I.⎯THE EXECUTIVE
            CHAPTER II.⎯PARLIAMENT
            CHAPTER V.⎯THE HIGH COURTS IN THE STATES

        The exact separator varies depending on PDF extraction.
        """

        match = re.match(
            r"^CHAPTER\s+"
            r"([IVXLCDM]+)"
            r"\s*"
            r"(?:\.\s*)?"
            r"(?:[^\w\s]+[\s]*)?"
            r"(.*)$",
            line,
            re.IGNORECASE,
        )

        if not match:
            return None

        chapter_id = match.group(1).upper()
        chapter_title = match.group(2).strip()

        return chapter_id, chapter_title

    # ================================================================
    # CONSTITUTION ARTICLE DETECTION
    # ================================================================

    @classmethod
    def _find_article_starts(
        cls,
        line: str,
    ) -> list[dict[str, str]]:
        """
        Find one or more Article starts in a Contents line.

        Supported examples:

            21. Protection of life and personal liberty.
            21A. Right to education.
            302.
            243-I.
            243-O.
            371-I.
            239AA.
            [238.
            [390.
            [390. ... [391. ...

        Critical restriction:

        Article identifiers must occur at the beginning of the line
        or immediately after '['.

        Therefore the "1950." appearing inside Article 390 cannot
        accidentally become Article 950.
        """

        results: list[dict[str, str]] = []

        pattern = re.compile(
            r"(?:^|\[)"
            r"(?P<identifier>"
            r"\d{1,3}"
            r"(?:[A-Z]+)?"
            r"(?:-[A-Z])?"
            r")"
            r"\s*\."
            r"\s*"
            r"(?P<title>.*?)"
            r"(?="
            r"\[\s*\d{1,3}"
            r"(?:[A-Z]+)?"
            r"(?:-[A-Z])?"
            r"\s*\."
            r"|$"
            r")",
            re.IGNORECASE,
        )

        for match in pattern.finditer(line):
            identifier = match.group(
                "identifier"
            ).upper()

            if not cls._is_valid_article_identifier(
                identifier
            ):
                continue

            title = match.group(
                "title"
            ).strip()

            # Article is omitted if:
            #
            #   [238.
            #
            # or if the title itself explicitly contains Omitted.
            #
            # The latter is necessary for PDF extraction variants.
            is_omitted = (
                line[match.start()] == "["
                or bool(
                    re.search(
                        r"\bOmitted\b",
                        title,
                        re.IGNORECASE,
                    )
                )
            )

            results.append(
                {
                    "identifier": identifier,
                    "title": title,
                    "status": (
                        "omitted"
                        if is_omitted
                        else "active"
                    ),
                }
            )

        return results

    # ================================================================
    # ARTICLE IDENTIFIER VALIDATION
    # ================================================================

    @staticmethod
    def _is_valid_article_identifier(
        identifier: str,
    ) -> bool:
        """
        Validate the syntactic form of a Constitution Article ID.

        Examples accepted:

            1
            21A
            124A
            239AA
            243-I
            243-O
            371-I

        Examples rejected:

            023
            950
            arbitrary malformed strings
        """

        match = re.fullmatch(
            r"(?P<number>\d{1,3})"
            r"(?:[A-Z]+)?"
            r"(?:-[A-Z])?",
            identifier,
            re.IGNORECASE,
        )

        if not match:
            return False

        number_text = match.group(
            "number"
        )

        # Reject OCR/PDF artifacts such as 023.
        if (
            len(number_text) > 1
            and number_text.startswith("0")
        ):
            return False

        number = int(number_text)

        # Article numbering in the Constitution ends at 395.
        if number < 1 or number > 395:
            return False

        return True

    # ================================================================
    # SCHEDULE BOUNDARY
    # ================================================================

    @staticmethod
    def _is_schedule_boundary(
        line: str,
    ) -> bool:
        """
        Detect the transition:

            SCHEDULES

        after Article 395.
        """

        normalized = line.strip().upper()

        return normalized in {
            "SCHEDULES",
            "THE SCHEDULES",
        }

    # ================================================================
    # STRUCTURAL NOISE
    # ================================================================

    @staticmethod
    def _is_structural_noise(
        line: str,
    ) -> bool:
        return line.strip().upper() in {
            "CONTENTS",
            "ARTICLES",
            "CHAPTERS",
            "PARTS",
            "SECTIONS",
            "SCHEDULES",
            "APPENDICES",
        }

    # ================================================================
    # CHAPTER KEY
    # ================================================================

    @staticmethod
    def _chapter_key(
        part: str | None,
        chapter: str,
    ) -> str:
        """
        Store chapters uniquely.

        Example:

            V:I
            V:II
            VI:I
            VI:II
        """

        if part is None:
            return chapter

        return f"{part}:{chapter}"