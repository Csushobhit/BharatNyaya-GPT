from __future__ import annotations

from openai import OpenAI

from legal.config import get_settings


class OpenAIEmbeddings:
    def __init__(self) -> None:
        settings = get_settings()

        self.client = OpenAI(
            api_key=settings.openai_api_key
        )
        self.model = settings.embedding_model

    def embed_documents(
        self,
        texts: list[str],
    ) -> list[list[float]]:
        response = self.client.embeddings.create(
            model=self.model,
            input=texts,
        )

        return [
            item.embedding
            for item in response.data
        ]

    def embed_query(
        self,
        text: str,
    ) -> list[float]:
        response = self.client.embeddings.create(
            model=self.model,
            input=text,
        )

        return response.data[0].embedding