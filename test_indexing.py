from legal.domain.legal_models import LegalDocument, LegalDocumentType
from legal.ingestion.pipeline import LegalIngestionPipeline
from legal.infrastructure.embeddings.openai_embeddings import OpenAIEmbeddings
from legal.infrastructure.vector_store.chroma_store import ChromaStore


def index_document(
    pipeline,
    embeddings,
    store,
    document,
):
    chunks = pipeline.ingest(document)

    print(
        f"{document.document_id}: "
        f"{len(chunks)} chunks"
    )

    batch_size = 50

    for i in range(0, len(chunks), batch_size):
        batch = chunks[i:i + batch_size]

        vectors = embeddings.embed_documents(
            [chunk.text for chunk in batch]
        )

        store.add_chunks(
            batch,
            vectors,
        )

        print(
            f"Indexed {min(i + batch_size, len(chunks))}"
            f"/{len(chunks)}"
        )


pipeline = LegalIngestionPipeline()
embeddings = OpenAIEmbeddings()
store = ChromaStore()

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

for document in documents:
    index_document(
        pipeline,
        embeddings,
        store,
        document,
    )

print("Final Chroma count:", store.count())