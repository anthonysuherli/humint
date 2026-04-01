from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, FundingRoundExtraction
from app.services.query_engine import QueryStrategy


class FundingFacet(BaseFacet):
    name = "funding"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" funding round investors raised startup', priority=1),
            QueryStrategy(template='"{company}" Series A B C funding valuation', priority=1),
            QueryStrategy(template='"{company}" Crunchbase funding', domain_filter="site:crunchbase.com", priority=2),
            QueryStrategy(template='"{company}" venture capital investment raised', priority=2),
            QueryStrategy(template='"{company}" seed round angel investor pre-seed', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        rounds = await self.extractor.extract(
            content=content,
            response_model=list[FundingRoundExtraction],
            prompt=(
                f"Extract funding round information for '{company}'. "
                "Include round type, amount, date, investors, valuation. "
                "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
            ),
        )
        findings = []
        for rnd in (rounds if isinstance(rounds, list) else []):
            confidence = rnd.confidence if rnd.confidence is not None else 0.7
            findings.append(FindingCreate(
                entity_type="company", entity_name=company, facet="funding",
                category="funding_round", content=rnd.model_dump(exclude_none=True, exclude={"confidence"}),
                source_url=source_url, source_query=source_query,
                confidence=confidence, extraction_method="crawl4ai_llm",
                provenance_chain=[{"url": source_url, "query": source_query}],
            ))
        return findings
