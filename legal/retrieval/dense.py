from __future__ import annotations

from legal.domain.legal_models import (
    LegalChunk,
    LegalHierarchy,
)
from legal.infrastructure.embeddings.openai_embeddings import (
    OpenAIEmbeddings,
)
from legal.infrastructure.vector_store.chroma_store import (
    ChromaStore,
)


class DenseRetriever:
    def __init__(
        self,
        embeddings: OpenAIEmbeddings | None = None,
        store: ChromaStore | None = None,
    ) -> None:
        self.embeddings = embeddings or OpenAIEmbeddings()
        self.store = store or ChromaStore()

    def search(
        self,
        query: str,
        top_k: int = 20,
    ) -> list[LegalChunk]:
        query_embedding = self.embeddings.embed_query(
            query
        )

        results = self.store.search(
            query_embedding=query_embedding,
            top_k=top_k,
        )

        return self._to_chunks(results)

    @staticmethod
    def _to_chunks(
        results: dict,
    ) -> list[LegalChunk]:
        chunks: list[LegalChunk] = []

        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        ids = results.get("ids", [[]])[0]

        for document, metadata, chunk_id in zip(
            documents,
            metadatas,
            ids,
        ):
            chunks.append(
                LegalChunk(
                    chunk_id=chunk_id,
                    document_id=metadata["document_id"],
                    text=document,
                    pdf_page_start=int(
                        metadata["pdf_page_start"]
                    ),
                    pdf_page_end=int(
                        metadata["pdf_page_end"]
                    ),
                    document_page_start=(
                        int(metadata["document_page_start"])
                        if metadata.get("document_page_start")
                        else None
                    ),
                    document_page_end=(
                        int(metadata["document_page_end"])
                        if metadata.get("document_page_end")
                        else None
                    ),
                    hierarchy=LegalHierarchy(
                        part=metadata.get("part"),
                        chapter=metadata.get("chapter"),
                        section=metadata.get("section"),
                        article=metadata.get("article"),
                        subsection=metadata.get("subsection"),
                        clause=metadata.get("clause"),
                        schedule=metadata.get("schedule"),
                        appendix=metadata.get("appendix"),
                    ),
                    metadata=metadata,
                )
            )

        return chunks