from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, SECFilingExtraction


class SECFacet(BaseFacet):
    name = "sec"

    async def _search(self, company: str, persons: list[str]) -> list[dict]:
        return await self.search.search(f'"{company}" SEC EDGAR Form D filing')

    async def _extract(self, company, persons, search_results, pages) -> list[FindingCreate]:
        content = "\n\n---\n\n".join(pages) if pages else "\n".join(
            r.get("content", "") for r in search_results
        )
        if not content.strip():
            return []

        extraction = await self.extractor.extract(
            content=content,
            response_model=SECFilingExtraction,
            prompt=(
                f"Extract SEC filing information for the company '{company}' from the following text. "
                "Look for Form D filings, offering amounts, exemption types, officers/directors, "
                "CIK numbers, and investor counts. Return structured data."
            ),
        )
        if not extraction or (isinstance(extraction, list) and not extraction):
            return []

        data = extraction if isinstance(extraction, SECFilingExtraction) else extraction
        source_url = search_results[0].get("url", "") if search_results else ""
        return [FindingCreate(
            entity_type="company", entity_name=company, facet="sec",
            category="sec_filing",
            content=data.model_dump(exclude_none=True) if hasattr(data, "model_dump") else {},
            source_url=source_url,
            confidence=0.7 if pages else 0.5,
            extraction_method="crawl4ai_llm" if pages else "tavily_summary",
        )]
