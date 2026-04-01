from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, PublicationExtraction


class AcademicFacet(BaseFacet):
    name = "academic"

    async def _search(self, company: str, persons: list[str]) -> list[dict]:
        results = []
        for person in persons:
            results.extend(await self.search.search(f'"{person}" research publications scholar academic papers'))
        return results

    async def _extract(self, company, persons, search_results, pages) -> list[FindingCreate]:
        content = "\n\n---\n\n".join(pages) if pages else "\n".join(
            r.get("content", "") for r in search_results
        )
        if not content.strip():
            return []

        findings = []
        for person in persons:
            pubs = await self.extractor.extract(
                content=content,
                response_model=list[PublicationExtraction],
                prompt=f"Extract academic publications for '{person}' from the text. Include title, journal, year, citation count.",
            )
            for pub in (pubs if isinstance(pubs, list) else []):
                findings.append(FindingCreate(
                    entity_type="person", entity_name=person, facet="academic",
                    category="publication", content=pub.model_dump(exclude_none=True),
                    source_url=search_results[0].get("url", "") if search_results else "",
                    confidence=0.6 if pages else 0.4,
                    extraction_method="crawl4ai_llm" if pages else "tavily_summary",
                ))
        return findings
