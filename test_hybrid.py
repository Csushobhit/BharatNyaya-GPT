from legal.domain.legal_models import (
    LegalDocument,
    LegalDocumentType,
)
from legal.ingestion.pipeline import LegalIngestionPipeline
from legal.retrieval.hybrid import HybridRetriever


pipeline = LegalIngestionPipeline()

documents = [
    LegalDocument(
        document_id="bns_2023",
        title="Bharatiya Nyaya Sanhita, 2023",
        document_type=LegalDocumentType.ACT,
        source_path="data/raw/bns/Bharatiya_Nyaya_Sanhita_2023.pdf",
        total_pages=0,
    ),
    LegalDocument(
        document_id="constitution_2026",
        title="Constitution of India",
        document_type=LegalDocumentType.CONSTITUTION,
        source_path="data/raw/constitution/Constitution_of_India_2026.pdf",
        total_pages=0,
    ),
]

chunks = []

for document in documents:
    document_chunks = pipeline.ingest(document)
    chunks.extend(document_chunks)

print("Total chunks:", len(chunks))

retriever = HybridRetriever()
retriever.build(chunks)

query = (
    "What is the punishment for murder "
    "under the Bharatiya Nyaya Sanhita?"
)

results = retriever.search(
    query,
    dense_top_k=20,
    bm25_top_k=20,
    top_k=10,
)

print("\nHybrid Results:")
print("---------------")

for rank, chunk in enumerate(results, start=1):
    print(
        rank,
        "|",
        chunk.document_id,
        "| section=",
        chunk.hierarchy.section,
        "| article=",
        chunk.hierarchy.article,
        "|",
        chunk.text[:180].replace("\n", " "),
    )