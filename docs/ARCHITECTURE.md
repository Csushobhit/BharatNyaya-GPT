'''mermaid
flowchart TD

    CLIENT["CLIENT"]
    FASTAPI["FastAPI"]
    INDEX["legal.index"]

    CLIENT --> FASTAPI
    FASTAPI --> INDEX

    INDEX --> QUERY["Query Pipeline"]
    INDEX --> INGEST["Ingestion Pipeline"]

    %% =========================
    %% QUERY PIPELINE
    %% =========================

    QUERY --> QU["Query Understanding"]
    QU --> SR["Scope Resolver"]

    SR -->|BNS| BNS_SCOPE["BNS Scope"]
    SR -->|CONSTITUTION| CONST_SCOPE["Constitution Scope"]
    SR -->|BOTH / UNKNOWN| BOTH_SCOPE["BNS + Constitution"]

    BNS_SCOPE --> RETRIEVAL["Hybrid Retrieval"]
    CONST_SCOPE --> RETRIEVAL
    BOTH_SCOPE --> RETRIEVAL

    RETRIEVAL --> DENSE["Dense Retrieval"]
    RETRIEVAL --> BM25["BM25 Retrieval"]

    DENSE --> RRF["RRF Fusion"]
    BM25 --> RRF

    RRF --> RERANK["Reranker"]
    RERANK --> CONTEXT["Context Builder"]
    CONTEXT --> LLM["LLM"]

    LLM --> CC["Citation + Confidence"]
    CC --> RESPONSE["Final Response"]

    %% =========================
    %% INGESTION PIPELINE
    %% =========================

    INGEST --> REGISTRY["Document Registry"]
    REGISTRY --> STRUCT["Structure Detection"]

    STRUCT --> BNS["BNS"]
    STRUCT --> CONSTITUTION["Constitution"]

    BNS --> BNS_EXTRACT["Section-aware Extraction"]
    CONSTITUTION --> CONST_EXTRACT["Article-aware Extraction"]

    BNS_EXTRACT --> CHUNKS["LegalChunk"]
    CONST_EXTRACT --> CHUNKS

    CHUNKS --> INDEXING["Indexing"]

    INDEXING --> DENSE_INDEX["Dense Index"]
    INDEXING --> BM25_INDEX["BM25 Index"]

    DENSE_INDEX -.-> DENSE
    BM25_INDEX -.-> BM25

    %% =========================
    %% RESPONSE CONNECTION
    %% =========================

    RESPONSE --> FASTAPI
'''