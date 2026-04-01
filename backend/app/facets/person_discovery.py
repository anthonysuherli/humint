from difflib import SequenceMatcher

from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, KeyPersonExtraction
from app.services.query_engine import QueryStrategy

MAX_PERSONS = 5
NAME_SIMILARITY_THRESHOLD = 0.85


class PersonDiscoveryFacet(BaseFacet):
    name = "person_discovery"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" founders CEO CTO executives leadership team', priority=1),
            QueryStrategy(template='"{company}" co-founder chief officer management', priority=1),
            QueryStrategy(template='"{company}" board of directors advisory', priority=2),
            QueryStrategy(template='"{company}" Crunchbase people', domain_filter="site:crunchbase.com", priority=2),
            QueryStrategy(template='"{company}" LinkedIn company', domain_filter="site:linkedin.com", priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content or len(content.strip()) < 50:
            return []

        extracted = await self.extractor.extract(
            content=content,
            response_model=list[KeyPersonExtraction],
            prompt=f"Identify key people associated with '{company}'. "
                   f"Focus on founders, co-founders, CEO, CTO, COO, and other C-suite executives. "
                   f"For each person, provide their full name, their title at the company, "
                   f"and a relevance score from 0 to 1 (1 = founder/CEO, 0.5 = VP/director). "
                   f"Return up to 8 persons, ranked by relevance.",
        )
        if not extracted or not isinstance(extracted, list):
            return []

        # Deduplicate by fuzzy name match
        unique = []
        for person in extracted:
            is_dup = False
            for existing in unique:
                ratio = SequenceMatcher(None, person.name.lower(), existing.name.lower()).ratio()
                if ratio >= NAME_SIMILARITY_THRESHOLD:
                    if person.relevance_score > existing.relevance_score:
                        unique.remove(existing)
                        unique.append(person)
                    is_dup = True
                    break
            if not is_dup:
                unique.append(person)

        # Sort by relevance, take top 5
        unique.sort(key=lambda p: p.relevance_score, reverse=True)
        top = unique[:MAX_PERSONS]

        findings = []
        for person in top:
            conf = person.confidence if person.confidence else 0.7
            findings.append(FindingCreate(
                entity_type="person",
                entity_name=person.name,
                facet="person_discovery",
                category="key_person",
                content=person.model_dump(exclude_none=True, exclude={"confidence"}),
                source_url=source_url,
                source_query=source_query,
                confidence=conf,
                extraction_method="crawl4ai_llm",
                provenance_chain=[{"url": source_url, "query": source_query}],
            ))
        return findings
