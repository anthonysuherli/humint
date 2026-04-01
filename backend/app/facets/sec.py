from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, SECFilingExtraction
from app.services.query_engine import QueryStrategy


class SECFacet(BaseFacet):
    name = "sec"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" SEC EDGAR Form D filing', domain_filter="site:sec.gov", priority=1),
            QueryStrategy(template='"{company}" securities offering registration exempt', priority=1),
            QueryStrategy(template='"{company}" private placement memorandum', priority=2),
            QueryStrategy(template='"{company}" {person} SEC officer director', domain_filter="site:sec.gov", priority=2),
            QueryStrategy(template='"{company}" accredited investor offering circular', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        extraction = await self.extractor.extract(
            content=content,
            response_model=SECFilingExtraction,
            prompt=(
                f"Extract SEC filing information for the company '{company}' from the following text. "
                "Look for Form D filings, offering amounts, exemption types, officers/directors, "
                "CIK numbers, and investor counts. Return structured data. "
                "Rate your confidence from 0.0 to 1.0 in the 'confidence' field."
            ),
        )
        if not extraction or (isinstance(extraction, list) and not extraction):
            return []

        data = extraction if isinstance(extraction, SECFilingExtraction) else extraction
        confidence = data.confidence if hasattr(data, "confidence") and data.confidence is not None else 0.7
        return [FindingCreate(
            entity_type="company", entity_name=company, facet="sec",
            category="sec_filing",
            content=data.model_dump(exclude_none=True, exclude={"confidence"}),
            source_url=source_url, source_query=source_query,
            confidence=confidence,
            extraction_method="crawl4ai_llm",
            provenance_chain=[{"url": source_url, "query": source_query}],
        )]
