from __future__ import annotations

from enum import Enum


class CorpusScope(str, Enum):
    BNS = "bns"
    CONSTITUTION = "constitution"
    BOTH = "both"


class CorpusScopeResolver:
    def resolve(self, query: str) -> CorpusScope:
        text = query.lower()

        constitution_terms = [
            "constitution",
            "article",
            "fundamental right",
            "fundamental rights",
            "directive principle",
            "directive principles",
            "constitutional",
            "preamble",
            "schedule",
        ]

        bns_terms = [
            "bns",
            "bharatiya nyaya sanhita",
            "bharatiya nyaya sahita",
            "section",
            "offence",
            "offense",
            "punishment",
            "imprisonment",
            "murder",
            "criminal",
            "abetment",
        ]

        has_constitution = any(
            term in text
            for term in constitution_terms
        )

        has_bns = any(
            term in text
            for term in bns_terms
        )

        if has_constitution and has_bns:
            return CorpusScope.BOTH

        if has_constitution:
            return CorpusScope.CONSTITUTION

        if has_bns:
            return CorpusScope.BNS

        return CorpusScope.BOTH