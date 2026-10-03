from __future__ import annotations

import chromadb

from legal.config import get_settings
from legal.domain.legal_models import LegalChunk


class ChromaStore:
    def __init__(self) -> None:
        settings = get_settings()

        self.client = chromadb.HttpClient(
            host=settings.chroma_host,
            port=settings.chroma_port,
        )

        self.collection = self.client.get_or_create_collection(
            name="bharatnyaya",
            metadata={
                "hnsw:space": "cosine",
            },
        )

    def add_chunks(
        self,
        chunks: list[LegalChunk],
        embeddings: list[list[float]],
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError(
                "Number of chunks and embeddings must match"
            )

        self.collection.upsert(
            ids=[
                chunk.chunk_id
                for chunk in chunks
            ],
            embeddings=embeddings,
            documents=[
                chunk.text
                for chunk in chunks
            ],
            metadatas=[
                self._build_metadata(chunk)
                for chunk in chunks
            ],
        )

    def search(
        self,
        query_embedding: list[float],
        top_k: int = 20,
    ) -> dict:
        return self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
        )

    def count(self) -> int:
        return self.collection.count()

    @staticmethod
    def _build_metadata(
        chunk: LegalChunk,
    ) -> dict[str, str]:
        metadata = dict(chunk.metadata)

        metadata.update(
            {
                "document_id": chunk.document_id,
                "pdf_page_start": str(
                    chunk.pdf_page_start
                ),
                "pdf_page_end": str(
                    chunk.pdf_page_end
                ),
            }
        )

        if chunk.document_page_start is not None:
            metadata["document_page_start"] = str(
                chunk.document_page_start
            )

        if chunk.document_page_end is not None:
            metadata["document_page_end"] = str(
                chunk.document_page_end
            )

        if chunk.hierarchy.part is not None:
            metadata["part"] = chunk.hierarchy.part

        if chunk.hierarchy.chapter is not None:
            metadata["chapter"] = chunk.hierarchy.chapter

        if chunk.hierarchy.section is not None:
            metadata["section"] = chunk.hierarchy.section

        if chunk.hierarchy.article is not None:
            metadata["article"] = chunk.hierarchy.article

        if chunk.hierarchy.subsection is not None:
            metadata["subsection"] = chunk.hierarchy.subsection

        if chunk.hierarchy.clause is not None:
            metadata["clause"] = chunk.hierarchy.clause

        if chunk.hierarchy.schedule is not None:
            metadata["schedule"] = chunk.hierarchy.schedule

        if chunk.hierarchy.appendix is not None:
            metadata["appendix"] = chunk.hierarchy.appendix

        return metadata