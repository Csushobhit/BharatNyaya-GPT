from legal.application.query_service import LegalQueryService
from legal.domain.models import LegalQueryRequest, LegalQueryResponse

_query_service = LegalQueryService()

def handle(request: LegalQueryRequest) -> LegalQueryResponse:
    return _query_service.handle(request)