from legal.ingestion.loaders.pdf_loader import PDFLoader
from legal.ingestion.boundary import DocumentBoundaryDetector
from legal.ingestion.inventory import LegalStructureInventoryBuilder
from legal.ingestion.metadata import LegalMetadataExtractor
from legal.ingestion.structure import LegalStructureExtractor


PDF_PATH = (
    "data/raw/constitution/"
    "Constitution_of_India_2026.pdf"
)


TARGETS = {
    "370",
    "371",
    "371A",
    "371B",
    "371C",
    "371D",
    "371E",
    "371F",
    "371G",
    "371H",
    "371-I",
    "371J",
    "372",
    "372A",
    "373",
    "374",
    "375",
    "376",
    "377",
    "378",
    "378A",
    "379",
    "380",
    "381",
    "382",
    "383",
    "384",
    "385",
    "386",
    "387",
    "388",
    "389",
    "390",
    "391",
    "392",
    "393",
    "394",
    "394A",
    "395",
}


def main() -> None:
    raw = PDFLoader().load(PDF_PATH)

    start = DocumentBoundaryDetector().find_start_page(
        raw,
        "constitution",
    )

    inventory = LegalStructureInventoryBuilder().build_constitution(
        raw,
        start,
    )

    expected = list(inventory.articles.keys())

    print("=== CANONICAL TAIL ===")

    start_index = expected.index("370")

    for article in expected[start_index:]:
        if article in TARGETS:
            entry = inventory.articles[article]

            print(
                article,
                "| status=",
                entry.status,
                "| part=",
                entry.parent,
            )

    print("\n=== PHYSICAL PDF HEADINGS ===")

    for page in raw.pages:
        if page.pdf_page_number < 260:
            continue

        if page.pdf_page_number > 280:
            break

        for line in page.text.splitlines():
            stripped = line.strip()

            if any(
                article in stripped
                for article in TARGETS
            ):
                print(
                    "PAGE",
                    page.pdf_page_number,
                    "|",
                    repr(stripped),
                )

    print("\n=== MATCHER TEST ===")

    for article in expected[start_index:]:
        if article not in TARGETS:
            continue

        entry = inventory.articles[article]

        # Search entire tail for a line containing the
        # canonical identifier.
        found = False

        for page in raw.pages:
            if page.pdf_page_number < 260:
                continue

            for line in page.text.splitlines():
                stripped = line.strip()

                result = (
                    LegalStructureExtractor
                    ._match_expected_constitution_article(
                        stripped,
                        article,
                    )
                )

                if result is not None:
                    print(
                        article,
                        "=> MATCH",
                        repr(stripped),
                        "|",
                        result,
                    )
                    found = True
                    break

            if found:
                break

        if not found:
            print(
                article,
                "=> NO DIRECT MATCH"
            )

    print("\n=== ACTUAL EXTRACTION ===")

    document = LegalMetadataExtractor().extract(raw)

    units = LegalStructureExtractor().extract(
        document,
        raw,
    )

    actual = [
        unit.hierarchy.article
        for unit in units
        if unit.hierarchy.article is not None
    ]

    print(
        "EXTRACTED ARTICLES:",
        len(actual),
    )

    print(
        "TAIL:",
        actual[actual.index("360"):]
        if "360" in actual
        else actual[-60:],
    )


if __name__ == "__main__":
    main()