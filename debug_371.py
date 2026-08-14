from legal.ingestion.loaders.pdf_loader import PDFLoader
from legal.ingestion.metadata import LegalMetadataExtractor
from legal.ingestion.structure import LegalStructureExtractor as E


WATCH = {
    "369",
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
}


original = E._match_expected_constitution_article


def wrapper(cls, line, expected):
    result = original(line, expected)

    if expected in WATCH or any(
        token in line
        for token in (
            "369.",
            "370.",
            "371.",
            "371A.",
            "371B.",
            "371C.",
            "371D.",
            "371E.",
            "371F.",
            "371G.",
            "371H.",
            "371-I.",
            "371J.",
            "372.",
        )
    ):
        print(
            "EXPECTED:",
            repr(expected),
            "| LINE:",
            repr(line),
            "| RESULT:",
            repr(result),
        )

    return result


E._match_expected_constitution_article = classmethod(wrapper)


pdf_path = "data/raw/constitution/Constitution_of_India_2026.pdf"

reader = PDFLoader().load(pdf_path)
document = LegalMetadataExtractor().extract(reader)

units = E().extract(document, reader)

ids = [
    unit.hierarchy.article
    for unit in units
    if unit.hierarchy.article is not None
]

print()
print("=" * 80)
print("FINAL RESULT")
print("=" * 80)

if "360" in ids:
    start = ids.index("360")
    print("ARTICLES FROM 360:")
    print(" -> ".join(ids[start:]))
else:
    print("ARTICLE 360 NOT FOUND")

print()
print("EXTRACTED ARTICLES:", len(ids))
print("UNIQUE ARTICLES:", len(set(ids)))