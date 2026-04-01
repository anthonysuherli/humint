from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, PatentExtraction
from app.services.query_engine import QueryStrategy


class PatentsFacet(BaseFacet):
    name = "patents"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" patent assignee USPTO', domain_filter="site:patents.google.com", priority=1),
            QueryStrategy(template='"{person}" patent inventor', domain_filter="site:patents.google.com", priority=1),
            QueryStrategy(template='"{company}" intellectual property patent filed', priority=2),
            QueryStrategy(template='"{person}" inventor assignee patent application', priority=2),
            QueryStrategy(template='"{company}" {person} patent grant', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        patents = await self.extractor.extract(
            content=content,
            response_model=list[PatentExtraction],
            prompt=(
                f"Extract patent information related to '{company}' or persons {persons}. "
                "Include title, patent number, date, co-inventors. "
                "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
            ),
        )
        findings = []
        for pat in (patents if isinstance(patents, list) else []):
            entity_name = company
            for person in persons:
                if pat.co_inventors and person.split()[-1].lower() in [n.lower() for n in pat.co_inventors]:
                    entity_name = person
                    break
            confidence = pat.confidence if pat.confidence is not None else 0.7
            findings.append(FindingCreate(
                entity_type="person" if entity_name != company else "company",
                entity_name=entity_name, facet="patents",
                category="patent", content=pat.model_dump(exclude_none=True, exclude={"confidence"}),
                source_url=source_url, source_query=source_query,
                confidence=confidence, extraction_method="crawl4ai_llm",
                provenance_chain=[{"url": source_url, "query": source_query}],
            ))
        return findings
