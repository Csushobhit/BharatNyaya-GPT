from legal.ingestion.loaders.pdf_loader import PDFLoader
from legal.ingestion.metadata import LegalMetadataExtractor
from legal.ingestion.structure import LegalStructureExtractor

original = LegalStructureExtractor._match_expected_constitution_article

def wrapper(line, expected):
    result = original(line, expected)

    if expected == "233A" or "233A" in line:
        print(
            "EXPECTED=", expected,
            "| LINE=", repr(line),
            "| RESULT=", repr(result)
        )

    return result

LegalStructureExtractor._match_expected_constitution_article = staticmethod(wrapper)

p = "data/raw/constitution/Constitution_of_India_2026.pdf"

r = PDFLoader().load(p)
d = LegalMetadataExtractor().extract(r)
u = LegalStructureExtractor().extract(d, r)

ids = [
    x.hierarchy.article
    for x in u
    if x.hierarchy.article is not None
]

print("--- RESULT ---")
print("233 PRESENT:", "233" in ids)
print("233A PRESENT:", "233A" in ids)
print("234 PRESENT:", "234" in ids)
print("LAST:", ids[-10:])
