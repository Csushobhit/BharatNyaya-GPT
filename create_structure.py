from pathlib import Path


DIRECTORIES = [
    # Application
    "app/api",

    # Public Legal module
    "legal",

    # Application layer
    "legal/application",

    # Domain layer
    "legal/domain",

    # Ingestion
    "legal/ingestion/loaders",

    # Retrieval
    "legal/retrieval",

    # Generation
    "legal/generation",

    # Citations
    "legal/citations",

    # Conversation memory
    "legal/memory",

    # Confidence
    "legal/confidence",

    # Evaluation
    "legal/evaluation",

    # Infrastructure
    "legal/infrastructure/vector_store",
    "legal/infrastructure/embeddings",
    "legal/infrastructure/llm",
    "legal/infrastructure/storage",

    # Data
    "data/raw/bns",
    "data/processed",
    "data/evaluation",

    # Tests
    "tests/unit",
    "tests/integration",
    "tests/evaluation",

    # Scripts
    "scripts",
]


FILES = [
    # Application
    "app/__init__.py",
    "app/main.py",
    "app/api/__init__.py",
    "app/api/legal_routes.py",

    # Public Legal module
    "legal/__init__.py",
    "legal/index.py",

    # Application layer
    "legal/application/__init__.py",
    "legal/application/query_service.py",
    "legal/application/ingestion_service.py",
    "legal/application/evaluation_service.py",

    # Domain layer
    "legal/domain/__init__.py",
    "legal/domain/models.py",
    "legal/domain/enums.py",
    "legal/domain/interfaces.py",

    # Ingestion
    "legal/ingestion/__init__.py",
    "legal/ingestion/metadata.py",
    "legal/ingestion/chunker.py",
    "legal/ingestion/pipeline.py",

    "legal/ingestion/loaders/__init__.py",
    "legal/ingestion/loaders/pdf_loader.py",
    "legal/ingestion/loaders/docx_loader.py",
    "legal/ingestion/loaders/txt_loader.py",
    "legal/ingestion/loaders/html_loader.py",

    # Retrieval
    "legal/retrieval/__init__.py",
    "legal/retrieval/dense.py",
    "legal/retrieval/bm25.py",
    "legal/retrieval/hybrid.py",
    "legal/retrieval/rrf.py",
    "legal/retrieval/reranker.py",

    # Generation
    "legal/generation/__init__.py",
    "legal/generation/prompt.py",
    "legal/generation/llm.py",
    "legal/generation/answer_generator.py",

    # Citations
    "legal/citations/__init__.py",
    "legal/citations/citation_builder.py",
    "legal/citations/source_mapper.py",

    # Memory
    "legal/memory/__init__.py",
    "legal/memory/conversation_memory.py",

    # Confidence
    "legal/confidence/__init__.py",
    "legal/confidence/confidence_scorer.py",

    # Evaluation
    "legal/evaluation/__init__.py",
    "legal/evaluation/dataset.py",
    "legal/evaluation/metrics.py",
    "legal/evaluation/runner.py",

    # Infrastructure
    "legal/infrastructure/__init__.py",

    "legal/infrastructure/vector_store/__init__.py",
    "legal/infrastructure/vector_store/chroma_store.py",

    "legal/infrastructure/embeddings/__init__.py",
    "legal/infrastructure/embeddings/openai_embeddings.py",

    "legal/infrastructure/llm/__init__.py",
    "legal/infrastructure/llm/openai_llm.py",

    "legal/infrastructure/storage/__init__.py",

    # Scripts
    "scripts/ingest.py",
    "scripts/evaluate.py",

    # Project configuration
    ".env",
    ".env.example",
    ".gitignore",
    "Dockerfile",
    "docker-compose.yml",
    "requirements.txt",
    "pyproject.toml",
    "README.md",
]


def create_structure() -> None:
    root = Path(".")

    for directory in DIRECTORIES:
        (root / directory).mkdir(parents=True, exist_ok=True)

    for file in FILES:
        path = root / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)

    print("BharatNyaya-GPT project structure created successfully.")
    print(f"Directories: {len(DIRECTORIES)}")
    print(f"Files:       {len(FILES)}")


if __name__ == "__main__":
    create_structure()