from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, NewsExtraction
from app.services.query_engine import QueryStrategy


class NewsFacet(BaseFacet):
    name = "news"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" news announcement recent', priority=1),
            QueryStrategy(template='"{company}" "{person}" news', priority=1),
            QueryStrategy(template='"{company}" press release launch', priority=2),
            QueryStrategy(template='"{company}" controversy lawsuit regulatory investigation', priority=2),
            QueryStrategy(template='"{company}" acquisition partnership deal', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        news_items = await self.extractor.extract(
            content=content,
            response_model=list[NewsExtraction],
            prompt=(
                f"Extract news articles mentioning '{company}' or {persons}. "
                "Include headline, summary, source, date, and sentiment (positive/neutral/negative). "
                "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
            ),
        )
        findings = []
        for item in (news_items if isinstance(news_items, list) else []):
            confidence = item.confidence if item.confidence is not None else 0.6
            findings.append(FindingCreate(
                entity_type="company", entity_name=company, facet="news",
                category="news_article", content=item.model_dump(exclude_none=True, exclude={"confidence"}),
                source_url=source_url, source_query=source_query,
                confidence=confidence, extraction_method="crawl4ai_llm",
                provenance_chain=[{"url": source_url, "query": source_query}],
            ))
        return findings
