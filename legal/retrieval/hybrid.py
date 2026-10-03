from __future__ import annotations

from legal.domain.legal_models import LegalChunk
from legal.retrieval.bm25 import BM25Retriever
from legal.retrieval.dense import DenseRetriever
from legal.retrieval.rrf import RRFFusion


class HybridRetriever:
    def __init__(
        self,
        dense: DenseRetriever | None = None,
        bm25: BM25Retriever | None = None,
        rrf: RRFFusion | None = None,
    ) -> None:
        self.dense = dense or DenseRetriever()
        self.bm25 = bm25 or BM25Retriever()
        self.rrf = rrf or RRFFusion()

    def build(
        self,
        chunks: list[LegalChunk],
    ) -> None:
        self.bm25.build(chunks)

    def search(
        self,
        query: str,
        dense_top_k: int = 20,
        bm25_top_k: int = 20,
        top_k: int = 20,
    ) -> list[LegalChunk]:
        dense_results = self.dense.search(
            query,
            dense_top_k,
        )

        bm25_results = self.bm25.search(
            query,
            bm25_top_k,
        )

        return self.rrf.fuse(
            [dense_results, bm25_results],
            top_k,
        )
