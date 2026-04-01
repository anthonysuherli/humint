from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, PatentExtraction


class PatentsFacet(BaseFacet):
    name = "patents"

    async def _search(self, company: str, persons: list[str]) -> list[dict]:
        results = await self.search.search(f'"{company}" patent assignee USPTO')
        for person in persons:
            results.extend(await self.search.search(f'"{person}" patent inventor'))
        return results

    async def _extract(self, company, persons, search_results, pages) -> list[FindingCreate]:
        content = "\n\n---\n\n".join(pages) if pages else "\n".join(
            r.get("content", "") for r in search_results
        )
        if not content.strip():
            return []

        patents = await self.extractor.extract(
            content=content,
            response_model=list[PatentExtraction],
            prompt=f"Extract patent information related to '{company}' or persons {persons}. Include title, patent number, date, co-inventors.",
        )
        findings = []
        for pat in (patents if isinstance(patents, list) else []):
            entity_name = company
            for person in persons:
                if pat.co_inventors and person.split()[-1].lower() in [n.lower() for n in pat.co_inventors]:
                    entity_name = person
                    break
            findings.append(FindingCreate(
                entity_type="person" if entity_name != company else "company",
                entity_name=entity_name, facet="patents",
                category="patent", content=pat.model_dump(exclude_none=True),
                source_url=search_results[0].get("url", "") if search_results else "",
                confidence=0.7 if pages else 0.5,
                extraction_method="crawl4ai_llm" if pages else "tavily_summary",
            ))
        return findings
