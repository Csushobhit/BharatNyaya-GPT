from pydantic import BaseModel, Field
class LegalQueryRequest(BaseModel):
    query: str = Field(..., min_length=1)
    conversation_id: str | None = None


class LegalSource(BaseModel):
    document: str
    section: str | None = None
    page: int | None = None
    chunk_id: str | None = None


class LegalQueryResponse(BaseModel):
    answer: str
    confidence: float = Field(ge=0.0, le=1.0)
    grounded: bool
    sources: list[LegalSource] = Field(default_factory=list)
    conversation_id: str | None = None