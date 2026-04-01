from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, PublicationExtraction
from app.services.query_engine import QueryStrategy


class AcademicFacet(BaseFacet):
    name = "academic"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{person}" research publications scholar academic papers', priority=1),
            QueryStrategy(template='"{person}" Google Scholar citations', domain_filter="site:scholar.google.com", priority=1),
            QueryStrategy(template='"{person}" university professor researcher', priority=2),
            QueryStrategy(template='"{person}" peer reviewed journal conference proceedings', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        findings = []
        for person in persons:
            pubs = await self.extractor.extract(
                content=content,
                response_model=list[PublicationExtraction],
                prompt=(
                    f"Extract academic publications for '{person}' from the text. "
                    "Include title, journal, year, citation count. "
                    "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
                ),
            )
            for pub in (pubs if isinstance(pubs, list) else []):
                confidence = pub.confidence if pub.confidence is not None else 0.6
                findings.append(FindingCreate(
                    entity_type="person", entity_name=person, facet="academic",
                    category="publication", content=pub.model_dump(exclude_none=True, exclude={"confidence"}),
                    source_url=source_url, source_query=source_query,
                    confidence=confidence, extraction_method="crawl4ai_llm",
                    provenance_chain=[{"url": source_url, "query": source_query}],
                ))
        return findings
