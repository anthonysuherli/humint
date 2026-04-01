from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, NewsExtraction


class NewsFacet(BaseFacet):
    name = "news"

    async def _search(self, company: str, persons: list[str]) -> list[dict]:
        person_str = " OR ".join(f'"{p}"' for p in persons)
        return await self.search.search(f'"{company}" {person_str} news recent')

    async def _extract(self, company, persons, search_results, pages) -> list[FindingCreate]:
        content = "\n\n---\n\n".join(pages) if pages else "\n".join(
            r.get("content", "") for r in search_results
        )
        if not content.strip():
            return []

        news_items = await self.extractor.extract(
            content=content,
            response_model=list[NewsExtraction],
            prompt=f"Extract news articles mentioning '{company}' or {persons}. Include headline, summary, source, date, and sentiment (positive/neutral/negative).",
        )
        findings = []
        for item in (news_items if isinstance(news_items, list) else []):
            findings.append(FindingCreate(
                entity_type="company", entity_name=company, facet="news",
                category="news_article", content=item.model_dump(exclude_none=True),
                source_url=search_results[0].get("url", "") if search_results else "",
                confidence=0.6 if pages else 0.4,
                extraction_method="crawl4ai_llm" if pages else "tavily_summary",
            ))
        return findings
