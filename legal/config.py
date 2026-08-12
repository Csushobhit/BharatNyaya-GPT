from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "BharatNyaya-GPT"
    app_env: str = "development"
    log_level: str = "INFO"

    openai_api_key: str = ""

    llm_provider: str = "openai"
    llm_model: str = "gpt-4o"

    embedding_model: str = "text-embedding-3-small"

    chroma_host: str = "localhost"
    chroma_port: int = 8000

    chunk_size: int = 800
    chunk_overlap: int = 120

    dense_top_k: int = 20
    bm25_top_k: int = 20
    rrf_top_k: int = 20
    rerank_top_k: int = 6

    confidence_threshold: float = 0.60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()