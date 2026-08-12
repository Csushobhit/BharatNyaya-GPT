from pathlib import Path
import re

import fitz


DOCUMENTS = {
    "BNS": Path("../data/raw/bns/Bharatiya_Nyaya_Sanhita_2023.pdf"),
    "CONSTITUTION": Path("../data/raw/constitution/Constitution_of_India_2026.pdf"),
}


PATTERNS = {
    "chapter": re.compile(r"^\s*CHAPTER\s+[IVXLCDM]+\b", re.IGNORECASE),
    "section": re.compile(r"^\s*\d+\.\s+\S+"),
    "article": re.compile(r"^\s*(?:ARTICLE|Article)\s+\d+[A-Z]?(?:\.|\s|$)"),
    "part": re.compile(r"^\s*PART\s+[IVXLCDM]+\b", re.IGNORECASE),
    "schedule": re.compile(r"^\s*(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH|NINTH|TENTH|ELEVENTH|TWELFTH)\s+SCHEDULE\b", re.IGNORECASE),
}


def inspect_structure(name: str, path: Path) -> None:
    print("\n" + "=" * 80)
    print(f"{name} STRUCTURE")
    print("=" * 80)

    document = fitz.open(path)

    matches = []

    for page_number, page in enumerate(document, start=1):
        lines = page.get_text("text").splitlines()

        for line in lines:
            line = " ".join(line.split())

            if not line:
                continue

            for structure_type, pattern in PATTERNS.items():
                if pattern.match(line):
                    matches.append(
                        (page_number, structure_type, line)
                    )

    for page_number, structure_type, line in matches[:100]:
        print(
            f"Page {page_number:>3} | "
            f"{structure_type:<10} | "
            f"{line}"
        )

    print(f"\nTotal structural matches: {len(matches)}")

    document.close()


def show_selected_pages(
    name: str,
    path: Path,
    pages: list[int],
) -> None:
    print("\n" + "=" * 80)
    print(f"{name} SELECTED PAGES")
    print("=" * 80)

    document = fitz.open(path)

    for page_number in pages:
        if page_number > len(document):
            continue

        page = document[page_number - 1]

        print(f"\n--- PAGE {page_number} ---")
        print(page.get_text("text")[:5000])

    document.close()


def main() -> None:
    for name, path in DOCUMENTS.items():
        inspect_structure(name, path)

    show_selected_pages(
        "BNS",
        DOCUMENTS["BNS"],
        [4, 5, 6, 7, 20, 50, 100],
    )

    show_selected_pages(
        "CONSTITUTION",
        DOCUMENTS["CONSTITUTION"],
        [4, 5, 6, 20, 50, 100, 200, 300, 400],
    )


if __name__ == "__main__":
    main()