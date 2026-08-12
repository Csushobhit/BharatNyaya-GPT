from legal.domain.models import LegalQueryRequest, LegalQueryResponse


class LegalQueryService:
    def handle(self, request: LegalQueryRequest) -> LegalQueryResponse:
        return LegalQueryResponse(
            answer="Legal query processing is not implemented yet.",
            confidence=0.0,
            grounded=False,
            sources=[],
            conversation_id=request.conversation_id,
        )