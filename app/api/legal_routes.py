from fastapi import APIRouter

from legal import index
from legal.domain.models import (
    LegalQueryRequest,
    LegalQueryResponse,
)


router = APIRouter(prefix="/legal", tags=["Legal"])


@router.post("/query", response_model=LegalQueryResponse)
def query(request: LegalQueryRequest) -> LegalQueryResponse:
    return index.handle(request)