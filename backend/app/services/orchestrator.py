import asyncio
import logging
import time
from typing import Callable, Awaitable

from app.config import settings
from app.facets.base import BaseFacet
from app.facets.sec import SECFacet
from app.facets.background import BackgroundFacet
from app.facets.academic import AcademicFacet
from app.facets.patents import PatentsFacet
from app.facets.funding import FundingFacet
from app.facets.news import NewsFacet
from app.schemas.findings import FindingCreate
from app.services.merger import FindingMerger

logger = logging.getLogger(__name__)

ALL_FACET_NAMES = ["sec", "background", "academic", "patents", "funding", "news"]


class Orchestrator:
    def __init__(self, facets: list[BaseFacet] | None = None):
        if facets is not None:
            self.facets = facets
        else:
            self.facets = [
                SECFacet(), BackgroundFacet(), AcademicFacet(),
                PatentsFacet(), FundingFacet(), NewsFacet(),
            ]
        self.all_facet_names = ALL_FACET_NAMES
        self.merger = FindingMerger()
        self.crawl_semaphore = asyncio.Semaphore(settings.max_concurrent_crawls)
        self.extraction_semaphore = asyncio.Semaphore(settings.max_concurrent_extractions)

    async def run(
        self,
        company: str,
        persons: list[str],
        on_progress: Callable[[str, str], Awaitable[None]] | Callable,
    ) -> list[FindingCreate]:
        async def safe_run(facet: BaseFacet) -> tuple[str, list[FindingCreate]]:
            try:
                findings = await facet.run(
                    company, persons, on_progress,
                    crawl_semaphore=self.crawl_semaphore,
                    extraction_semaphore=self.extraction_semaphore,
                )
                return facet.name, findings
            except Exception as e:
                logger.error(f"Facet {facet.name} failed: {e}")
                return facet.name, []

        results = await asyncio.gather(*[safe_run(f) for f in self.facets])

        # Cross-facet merge
        facet_results = {name: findings for name, findings in results}
        merged = self.merger.merge_across_facets(facet_results)
        return merged

    def assemble(
        self,
        company_name: str,
        person_names: list[str],
        findings: list[FindingCreate],
    ) -> dict:
        facets_with_data = {f.facet for f in findings}
        facets_completed = sorted(facets_with_data)
        facets_empty = sorted(set(self.all_facet_names) - facets_with_data)

        company_findings = [f for f in findings if f.entity_type == "company"]
        person_findings = [f for f in findings if f.entity_type == "person"]

        company_data = None
        if company_findings:
            company_data = {}
            for f in company_findings:
                company_data.update(f.content)

        persons_data = []
        for name in person_names:
            pf = [f for f in person_findings if f.entity_name == name]
            person = {"full_name": name, "roles": [], "education": [], "patents": [], "publications": []}
            for f in pf:
                if f.category == "role":
                    person["roles"].append(f.content)
                elif f.category == "education":
                    person["education"].append(f.content)
                elif f.category == "patent":
                    person["patents"].append(f.content)
                elif f.category == "publication":
                    person["publications"].append(f.content)
            persons_data.append(person)

        news_data = [f.content for f in findings if f.facet == "news"]

        return {
            "company_name": company_name,
            "company": company_data,
            "persons": persons_data,
            "news": news_data,
            "findings": [f.model_dump() for f in findings],
            "metadata": {
                "facets_completed": facets_completed,
                "facets_empty": facets_empty,
                "total_findings": len(findings),
            },
        }
