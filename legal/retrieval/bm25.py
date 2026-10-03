from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from legal.domain.legal_models import LegalChunk


class BM25Retriever:
    def __init__(self) -> None:
        self.chunks: list[LegalChunk] = []
        self.index: BM25Okapi | None = None

    def build(
        self,
        chunks: list[LegalChunk],
    ) -> None:
        self.chunks = chunks

        tokenized_documents = [
            self._tokenize(chunk.text)
            for chunk in chunks
        ]

        self.index = BM25Okapi(
            tokenized_documents
        )

    def search(
        self,
        query: str,
        top_k: int = 20,
    ) -> list[LegalChunk]:
        if self.index is None:
            raise RuntimeError(
                "BM25 index has not been built"
            )

        tokens = self._tokenize(query)

        scores = self.index.get_scores(tokens)

        ranked_indices = sorted(
            range(len(scores)),
            key=lambda index: scores[index],
            reverse=True,
        )

        return [
            self.chunks[index]
            for index in ranked_indices[:top_k]
            if scores[index] > 0
        ]

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return re.findall(
            r"\b\w+\b",
            text.lower(),
        )