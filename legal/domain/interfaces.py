from typing import Protocol

from legal.domain.models import LegalQueryRequest, LegalQueryResponse


class QueryService(Protocol):
    def handle(self, request: LegalQueryRequest) -> LegalQueryResponse:
        ...
    