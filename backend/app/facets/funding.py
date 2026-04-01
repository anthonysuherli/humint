from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, FundingRoundExtraction


class FundingFacet(BaseFacet):
    name = "funding"

    async def _search(self, company: str, persons: list[str]) -> list[dict]:
        return await self.search.search(f'"{company}" funding round investors raised startup')

    async def _extract(self, company, persons, search_results, pages) -> list[FindingCreate]:
        content = "\n\n---\n\n".join(pages) if pages else "\n".join(
            r.get("content", "") for r in search_results
        )
        if not content.strip():
            return []

        rounds = await self.extractor.extract(
            content=content,
            response_model=list[FundingRoundExtraction],
            prompt=f"Extract funding round information for '{company}'. Include round type, amount, date, investors, valuation.",
        )
        findings = []
        for rnd in (rounds if isinstance(rounds, list) else []):
            findings.append(FindingCreate(
                entity_type="company", entity_name=company, facet="funding",
                category="funding_round", content=rnd.model_dump(exclude_none=True),
                source_url=search_results[0].get("url", "") if search_results else "",
                confidence=0.7 if pages else 0.5,
                extraction_method="crawl4ai_llm" if pages else "tavily_summary",
            ))
        return findings
