from __future__ import annotations

from legal.domain.legal_models import LegalChunk


class RRFFusion:
    def __init__(
        self,
        k: int = 60,
    ) -> None:
        self.k = k

    def fuse(
        self,
        result_lists: list[list[LegalChunk]],
        top_k: int = 20,
    ) -> list[LegalChunk]:
        scores: dict[str, float] = {}
        chunks: dict[str, LegalChunk] = {}

        for results in result_lists:
            for rank, chunk in enumerate(
                results,
                start=1,
            ):
                scores[chunk.chunk_id] = (
                    scores.get(chunk.chunk_id, 0.0)
                    + 1.0 / (self.k + rank)
                )

                chunks[chunk.chunk_id] = chunk

        ranked_ids = sorted(
            scores,
            key=scores.get,
            reverse=True,
        )

        return [
            chunks[chunk_id]
            for chunk_id in ranked_ids[:top_k]
        ]