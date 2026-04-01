import asyncio
import logging
import time
from typing import Callable, Awaitable

from app.config import settings
from app.facets.base import BaseFacet
from app.facets.company_profile import CompanyProfileFacet
from app.facets.person_discovery import PersonDiscoveryFacet
from app.facets.sec import SECFacet
from app.facets.background import BackgroundFacet
from app.facets.academic import AcademicFacet
from app.facets.patents import PatentsFacet
from app.facets.funding import FundingFacet
from app.facets.news import NewsFacet
from app.schemas.findings import FindingCreate
from app.services.merger import FindingMerger

logger = logging.getLogger(__name__)

PHASE1_FACET_NAMES = ["company_profile", "person_discovery", "funding", "sec", "news", "patents"]
PHASE2_FACET_NAMES = ["background", "academic", "patents"]


class CompanyOrchestrator:
    def __init__(self):
        self.phase1_facets: list[BaseFacet] = [
            CompanyProfileFacet(),
            PersonDiscoveryFacet(),
            FundingFacet(),
            SECFacet(),
            NewsFacet(),
            PatentsFacet(),
        ]
        self.merger = FindingMerger()
        self.crawl_semaphore = asyncio.Semaphore(settings.max_concurrent_crawls)
        self.extraction_semaphore = asyncio.Semaphore(settings.max_concurrent_extractions)

    async def run(
        self,
        company: str,
        on_progress: Callable[[str, str], Awaitable[None]] | Callable,
    ) -> list[FindingCreate]:
        # Phase 1: company intel + person discovery
        await on_progress("pipeline", "phase1_start")

        async def safe_run(facet: BaseFacet, persons: list[str]) -> tuple[str, list[FindingCreate]]:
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

        phase1_results = await asyncio.gather(*[
            safe_run(f, []) for f in self.phase1_facets
        ])
        phase1_findings = []
        for name, findings in phase1_results:
            phase1_findings.extend(findings)

        # Extract discovered persons
        discovered = self._extract_persons(phase1_findings)
        person_names = [p["name"] for p in discovered]
        await on_progress("discovery", f"found {len(person_names)} persons: {', '.join(person_names)}")

        # Phase 2: per-person deep dive
        await on_progress("pipeline", "phase2_start")
        phase2_tasks = []
        for person_name in person_names:
            phase2_tasks.append(safe_run(BackgroundFacet(), [person_name]))
            phase2_tasks.append(safe_run(AcademicFacet(), [person_name]))
            phase2_tasks.append(safe_run(PatentsFacet(), [person_name]))

        if phase2_tasks:
            phase2_results = await asyncio.gather(*phase2_tasks)
            for name, findings in phase2_results:
                phase1_findings.extend(findings)

        # Cross-facet merge
        all_findings = self.merger.merge_across_facets(
            {"all": phase1_findings}
        )
        return all_findings

    def _extract_persons(self, findings: list[FindingCreate]) -> list[dict]:
        """Extract discovered persons from key_person findings, deduplicated and sorted."""
        from difflib import SequenceMatcher
        persons = []
        for f in findings:
            if f.category == "key_person":
                persons.append({
                    "name": f.content.get("name", f.entity_name),
                    "title": f.content.get("title"),
                    "relevance_score": f.content.get("relevance_score", 0.5),
                })

        unique = []
        for p in persons:
            is_dup = False
            for u in unique:
                if SequenceMatcher(None, p["name"].lower(), u["name"].lower()).ratio() >= 0.85:
                    if p["relevance_score"] > u["relevance_score"]:
                        unique.remove(u)
                        unique.append(p)
                    is_dup = True
                    break
            if not is_dup:
                unique.append(p)

        unique.sort(key=lambda p: p["relevance_score"], reverse=True)
        return unique[:5]

    def assemble(self, company_name: str, findings: list[FindingCreate]) -> dict:
        """Build the report dict from all findings."""
        company_profile = {}
        for f in findings:
            if f.category == "company_profile":
                company_profile.update(f.content)

        company_narrative = {}
        for f in findings:
            if f.category == "company_narrative":
                for key in ("history_summary", "mission_vision", "products_description"):
                    val = f.content.get(key)
                    if val and len(val) > len(company_narrative.get(key, "")):
                        company_narrative[key] = val

        discovered_persons = self._extract_persons(findings)

        company_data = dict(company_profile)
        for f in findings:
            if f.entity_type == "company" and f.category not in ("company_profile", "company_narrative", "key_person"):
                company_data.update(f.content)

        person_names = [p["name"] for p in discovered_persons]
        persons_data = []
        for name in person_names:
            pf = [f for f in findings if f.entity_type == "person" and f.entity_name == name]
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

        all_facets = set(PHASE1_FACET_NAMES + PHASE2_FACET_NAMES)
        facets_with_data = {f.facet for f in findings}
        facets_completed = sorted(facets_with_data)
        facets_empty = sorted(all_facets - facets_with_data)

        return {
            "company_name": company_name,
            "company_profile": company_profile if company_profile else None,
            "company_narrative": company_narrative if company_narrative else None,
            "company": company_data if company_data else None,
            "persons": persons_data,
            "discovered_persons": discovered_persons,
            "news": news_data,
            "findings": [f.model_dump() for f in findings],
            "metadata": {
                "facets_completed": facets_completed,
                "facets_empty": facets_empty,
                "total_findings": len(findings),
                "persons_discovered": len(discovered_persons),
            },
        }
