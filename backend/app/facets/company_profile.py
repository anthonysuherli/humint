from app.facets.base import BaseFacet
from app.schemas.findings import (
    FindingCreate, CompanyProfileExtraction, CompanyNarrativeExtraction,
)
from app.services.query_engine import QueryStrategy


class CompanyProfileFacet(BaseFacet):
    name = "company_profile"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" about history founded mission', priority=1),
            QueryStrategy(template='"{company}" products services platform technology', priority=1),
            QueryStrategy(template='"{company}" vision strategy roadmap future', priority=2),
            QueryStrategy(template='"{company}" headquarters employees company size', priority=2),
            QueryStrategy(template='"{company}" Wikipedia', domain_filter="site:en.wikipedia.org", priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content or len(content.strip()) < 20:
            return []

        findings = []

        # Structured profile extraction
        profile = await self.extractor.extract(
            content=content,
            response_model=CompanyProfileExtraction,
            prompt=f"Extract factual company information for '{company}'. "
                   f"Include founding year, headquarters location, approximate employee count, "
                   f"industry classification, and official website URL.",
        )
        if profile and isinstance(profile, CompanyProfileExtraction):
            conf = profile.confidence if profile.confidence else 0.7
            findings.append(FindingCreate(
                entity_type="company",
                entity_name=company,
                facet="company_profile",
                category="company_profile",
                content=profile.model_dump(exclude_none=True, exclude={"confidence"}),
                source_url=source_url,
                source_query=source_query,
                confidence=conf,
                extraction_method="crawl4ai_llm",
                provenance_chain=[{"url": source_url, "query": source_query}],
            ))

        # Narrative extraction
        narrative = await self.extractor.extract(
            content=content,
            response_model=CompanyNarrativeExtraction,
            prompt=f"Write concise summaries about '{company}' based on the following text. "
                   f"For each section, write 2-3 sentences maximum. "
                   f"Sections: (1) history_summary — founding story and key milestones. "
                   f"(2) mission_vision — what the company aims to achieve. "
                   f"(3) products_description — what the company builds or sells.",
        )
        if narrative and isinstance(narrative, CompanyNarrativeExtraction):
            content_dict = narrative.model_dump(exclude_none=True, exclude={"confidence"})
            if content_dict:
                conf = narrative.confidence if narrative.confidence else 0.6
                findings.append(FindingCreate(
                    entity_type="company",
                    entity_name=company,
                    facet="company_profile",
                    category="company_narrative",
                    content=content_dict,
                    source_url=source_url,
                    source_query=source_query,
                    confidence=conf,
                    extraction_method="crawl4ai_llm",
                    provenance_chain=[{"url": source_url, "query": source_query}],
                ))

        return findings
