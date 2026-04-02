# Company Deep-Dive Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `POST /investigate/company` endpoint that accepts only a company name, auto-discovers key persons, and produces a comprehensive dossier with company narrative + full-background person profiles.

**Architecture:** Two-phase sequential pipeline. Phase 1 runs 6 facets in parallel (company profile, person discovery, funding, SEC, news, patents). Phase 2 uses discovered person names to run background, academic, and patent facets per person in parallel. Single `CompanyOrchestrator` manages both phases with shared rate-limit semaphores.

**Tech Stack:** FastAPI, asyncio, Pydantic, instructor + litellm (Claude Sonnet), Tavily search, Crawl4AI, Jinja2

**Spec:** `docs/superpowers/specs/2026-04-01-company-deep-dive-design.md`

---

### Task 1: Add New Extraction Models

**Files:**
- Modify: `backend/app/schemas/findings.py` (after line 65, before FindingCreate)
- Test: `backend/tests/test_schemas.py`

- [ ] **Step 1: Write failing test for new extraction models**

```python
# Add to backend/tests/test_schemas.py

def test_company_profile_extraction():
    from app.schemas.findings import CompanyProfileExtraction
    p = CompanyProfileExtraction(founded_year=2017, hq_location="Costa Mesa, CA", industry="Defense Technology", confidence=0.8)
    assert p.founded_year == 2017
    assert p.hq_location == "Costa Mesa, CA"
    d = p.model_dump(exclude_none=True, exclude={"confidence"})
    assert "confidence" not in d
    assert d["founded_year"] == 2017


def test_company_narrative_extraction():
    from app.schemas.findings import CompanyNarrativeExtraction
    n = CompanyNarrativeExtraction(
        history_summary="Founded in 2017 by Palmer Luckey.",
        mission_vision="Building next-gen defense technology.",
        products_description="Autonomous drones and sensors.",
        confidence=0.7,
    )
    assert n.history_summary.startswith("Founded")
    d = n.model_dump(exclude_none=True, exclude={"confidence"})
    assert "products_description" in d
    assert "confidence" not in d


def test_key_person_extraction():
    from app.schemas.findings import KeyPersonExtraction
    kp = KeyPersonExtraction(name="Palmer Luckey", title="Founder & CEO", relevance_score=1.0, confidence=0.9)
    assert kp.name == "Palmer Luckey"
    assert kp.relevance_score == 1.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_schemas.py::test_company_profile_extraction tests/test_schemas.py::test_company_narrative_extraction tests/test_schemas.py::test_key_person_extraction -v`
Expected: FAIL with `ImportError: cannot import name 'CompanyProfileExtraction'`

- [ ] **Step 3: Add the three new models to findings.py**

Add after `SECFilingExtraction` (after line 65), before `FindingCreate`:

```python
class CompanyProfileExtraction(BaseModel):
    founded_year: int | None = None
    hq_location: str | None = None
    employee_count: int | None = None
    industry: str | None = None
    website: str | None = None
    confidence: float | None = None


class CompanyNarrativeExtraction(BaseModel):
    history_summary: str | None = None
    mission_vision: str | None = None
    products_description: str | None = None
    confidence: float | None = None


class KeyPersonExtraction(BaseModel):
    name: str
    title: str | None = None
    relevance_score: float = 0.5
    confidence: float | None = None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_schemas.py -v`
Expected: ALL PASS

- [ ] **Step 5: Add CompanyInvestigateRequest to investigation.py**

Add to `backend/app/schemas/investigation.py`:

```python
class CompanyInvestigateRequest(BaseModel):
    company: str
```

- [ ] **Step 6: Commit**

```bash
git add backend/app/schemas/findings.py backend/app/schemas/investigation.py backend/tests/test_schemas.py
git commit -m "feat: add extraction models for company profile, narrative, and person discovery"
```

---

### Task 2: CompanyProfileFacet

**Files:**
- Create: `backend/app/facets/company_profile.py`
- Test: `backend/tests/test_facets.py`

- [ ] **Step 1: Write failing test**

```python
# Add to backend/tests/test_facets.py

import pytest
from unittest.mock import AsyncMock
from app.facets.company_profile import CompanyProfileFacet
from app.schemas.findings import CompanyProfileExtraction, CompanyNarrativeExtraction


@pytest.mark.asyncio
async def test_company_profile_facet_produces_findings():
    facet = CompanyProfileFacet()
    facet.search.search = AsyncMock(return_value=[
        {"url": "https://example.com/about", "title": "About Anduril", "content": "Anduril was founded in 2017."},
    ])
    facet.crawler._crawl_url = AsyncMock(return_value="Anduril Industries founded in 2017 in Costa Mesa.")
    facet.extractor.extract = AsyncMock(side_effect=lambda content, response_model, prompt, **kw:
        CompanyProfileExtraction(founded_year=2017, hq_location="Costa Mesa, CA", industry="Defense", confidence=0.8)
        if response_model == CompanyProfileExtraction
        else CompanyNarrativeExtraction(history_summary="Founded in 2017.", confidence=0.7)
    )

    findings = await facet.run("Anduril Industries", [], AsyncMock())
    assert len(findings) > 0
    categories = {f.category for f in findings}
    assert "company_profile" in categories or "company_narrative" in categories
    for f in findings:
        assert f.facet == "company_profile"
        assert f.entity_type == "company"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_facets.py::test_company_profile_facet_produces_findings -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.facets.company_profile'`

- [ ] **Step 3: Implement CompanyProfileFacet**

Create `backend/app/facets/company_profile.py`:

```python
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
        if not content or len(content.strip()) < 50:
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_facets.py::test_company_profile_facet_produces_findings -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/facets/company_profile.py backend/tests/test_facets.py
git commit -m "feat: CompanyProfileFacet with structured + narrative extraction"
```

---

### Task 3: PersonDiscoveryFacet

**Files:**
- Create: `backend/app/facets/person_discovery.py`
- Test: `backend/tests/test_facets.py`

- [ ] **Step 1: Write failing test**

```python
# Add to backend/tests/test_facets.py

from app.facets.person_discovery import PersonDiscoveryFacet
from app.schemas.findings import KeyPersonExtraction


@pytest.mark.asyncio
async def test_person_discovery_finds_persons():
    facet = PersonDiscoveryFacet()
    facet.search.search = AsyncMock(return_value=[
        {"url": "https://example.com/team", "title": "Team", "content": "Palmer Luckey founded Anduril."},
    ])
    facet.crawler._crawl_url = AsyncMock(return_value="Palmer Luckey is the founder. Brian Schimpf is CEO.")
    facet.extractor.extract = AsyncMock(return_value=[
        KeyPersonExtraction(name="Palmer Luckey", title="Founder", relevance_score=1.0, confidence=0.9),
        KeyPersonExtraction(name="Brian Schimpf", title="CEO", relevance_score=0.95, confidence=0.85),
    ])

    findings = await facet.run("Anduril Industries", [], AsyncMock())
    assert len(findings) >= 2
    names = {f.entity_name for f in findings}
    assert "Palmer Luckey" in names
    assert "Brian Schimpf" in names
    for f in findings:
        assert f.category == "key_person"
        assert f.entity_type == "person"
        assert f.content.get("title") is not None


@pytest.mark.asyncio
async def test_person_discovery_caps_at_5():
    facet = PersonDiscoveryFacet()
    facet.search.search = AsyncMock(return_value=[
        {"url": "https://example.com/team", "title": "Team", "content": "Large team page."},
    ])
    facet.crawler._crawl_url = AsyncMock(return_value="Many executives listed.")
    facet.extractor.extract = AsyncMock(return_value=[
        KeyPersonExtraction(name=f"Person {i}", title=f"Title {i}", relevance_score=1.0 - i * 0.1, confidence=0.8)
        for i in range(8)
    ])

    findings = await facet.run("TestCo", [], AsyncMock())
    assert len(findings) <= 5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_facets.py::test_person_discovery_finds_persons tests/test_facets.py::test_person_discovery_caps_at_5 -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement PersonDiscoveryFacet**

Create `backend/app/facets/person_discovery.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_facets.py::test_person_discovery_finds_persons tests/test_facets.py::test_person_discovery_caps_at_5 -v`
Expected: ALL PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/facets/person_discovery.py backend/tests/test_facets.py
git commit -m "feat: PersonDiscoveryFacet with dedup and top-5 cap"
```

---

### Task 4: Merger Category Matchers

**Files:**
- Modify: `backend/app/services/merger.py`
- Test: `backend/tests/test_merger.py`

- [ ] **Step 1: Write failing tests**

```python
# Add to backend/tests/test_merger.py

from app.services.merger import FindingMerger
from app.schemas.findings import FindingCreate


def _make_finding(**kwargs):
    defaults = {
        "entity_type": "company", "entity_name": "TestCo", "facet": "company_profile",
        "category": "company_profile", "content": {}, "confidence": 0.7,
        "extraction_method": "crawl4ai_llm",
    }
    defaults.update(kwargs)
    return FindingCreate(**defaults)


def test_merge_company_profile_deduplicates():
    merger = FindingMerger()
    findings = [
        _make_finding(content={"founded_year": 2017, "industry": "Defense"}, confidence=0.8),
        _make_finding(content={"founded_year": 2017, "hq_location": "Costa Mesa"}, confidence=0.6),
    ]
    merged = merger.merge_within_facet(findings)
    assert len(merged) == 1
    assert merged[0].content["founded_year"] == 2017
    assert merged[0].content.get("hq_location") == "Costa Mesa"


def test_merge_company_narrative_keeps_longest():
    merger = FindingMerger()
    findings = [
        _make_finding(category="company_narrative", content={"history_summary": "Short."}, confidence=0.5),
        _make_finding(category="company_narrative", content={"history_summary": "A much longer and more detailed history summary paragraph."}, confidence=0.7),
    ]
    merged = merger.merge_within_facet(findings)
    assert len(merged) == 1
    assert "longer" in merged[0].content["history_summary"]


def test_merge_key_person_deduplicates_by_name():
    merger = FindingMerger()
    findings = [
        _make_finding(entity_type="person", entity_name="Palmer Luckey", category="key_person",
                      content={"name": "Palmer Luckey", "title": "Founder"}, confidence=0.9),
        _make_finding(entity_type="person", entity_name="Palmer Luckey", category="key_person",
                      content={"name": "Palmer Luckey", "title": "CEO & Founder"}, confidence=0.7),
    ]
    merged = merger.merge_within_facet(findings)
    assert len(merged) == 1
    assert merged[0].confidence == 0.9
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_merger.py::test_merge_company_profile_deduplicates tests/test_merger.py::test_merge_company_narrative_keeps_longest tests/test_merger.py::test_merge_key_person_deduplicates_by_name -v`
Expected: FAIL (company_profile/company_narrative/key_person hit `_match_never`, so no merging)

- [ ] **Step 3: Add three matchers to FindingMerger**

In `backend/app/services/merger.py`, add the three match methods before `_match_never`:

```python
def _match_company_profile(self, a: FindingCreate, b: FindingCreate) -> bool:
    """Profiles for same entity always merge — combine structured fields."""
    return a.entity_name == b.entity_name

def _match_company_narrative(self, a: FindingCreate, b: FindingCreate) -> bool:
    """Narratives for same entity always merge — keep longest per section."""
    return a.entity_name == b.entity_name

def _match_key_person(self, a: FindingCreate, b: FindingCreate) -> bool:
    """Same person by fuzzy name match."""
    name_a = a.content.get("name", a.entity_name)
    name_b = b.content.get("name", b.entity_name)
    return self._similar(name_a, name_b)
```

Then update the `_get_match_fn` matchers dict to include:

```python
"company_profile": self._match_company_profile,
"company_narrative": self._match_company_narrative,
"key_person": self._match_key_person,
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_merger.py -v`
Expected: ALL PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/merger.py backend/tests/test_merger.py
git commit -m "feat: merger matchers for company_profile, company_narrative, key_person"
```

---

### Task 5: CompanyOrchestrator

**Files:**
- Create: `backend/app/services/company_orchestrator.py`
- Test: `backend/tests/test_orchestrator.py`

- [ ] **Step 1: Write failing test**

```python
# Add to backend/tests/test_orchestrator.py

import pytest
from unittest.mock import AsyncMock, patch
from app.services.company_orchestrator import CompanyOrchestrator
from app.schemas.findings import (
    CompanyProfileExtraction, CompanyNarrativeExtraction, KeyPersonExtraction,
    FundingRoundExtraction, NewsExtraction, SECFilingExtraction, PatentExtraction,
    RoleExtraction, EducationExtraction, PublicationExtraction,
)


def _mock_extractor(content, response_model, prompt, **kwargs):
    if response_model == CompanyProfileExtraction:
        return CompanyProfileExtraction(founded_year=2017, industry="Defense", confidence=0.8)
    if response_model == CompanyNarrativeExtraction:
        return CompanyNarrativeExtraction(history_summary="Founded in 2017.", confidence=0.7)
    if response_model == list[KeyPersonExtraction]:
        return [
            KeyPersonExtraction(name="Alice Smith", title="CEO", relevance_score=1.0, confidence=0.9),
            KeyPersonExtraction(name="Bob Jones", title="CTO", relevance_score=0.9, confidence=0.85),
        ]
    if response_model == list[FundingRoundExtraction]:
        return [FundingRoundExtraction(round_type="Seed", amount_usd=5_000_000, confidence=0.75)]
    if response_model == list[NewsExtraction]:
        return [NewsExtraction(headline="TestCo launches product", sentiment="positive", confidence=0.7)]
    if response_model == SECFilingExtraction:
        return SECFilingExtraction(cik="0001234567", confidence=0.8)
    if response_model == list[PatentExtraction]:
        return [PatentExtraction(title="Widget Patent", patent_number="US9999999", confidence=0.8)]
    if response_model == list[RoleExtraction]:
        return [RoleExtraction(title="CEO", company="TestCo", start_year=2017, confidence=0.85)]
    if response_model == list[EducationExtraction]:
        return [EducationExtraction(institution="MIT", degree="BS", field="CS", confidence=0.9)]
    if response_model == list[PublicationExtraction]:
        return [PublicationExtraction(title="Paper Title", journal="Nature", year=2020, confidence=0.65)]
    return []


@pytest.mark.asyncio
async def test_company_orchestrator_two_phase():
    orch = CompanyOrchestrator()

    for facet in orch.phase1_facets:
        facet.search.search = AsyncMock(return_value=[
            {"url": "https://example.com/page", "title": "Page", "content": "Content"},
        ])
        facet.crawler._crawl_url = AsyncMock(return_value="Crawled page content.")
        facet.extractor.extract = AsyncMock(side_effect=_mock_extractor)
        facet.extractor._extract = AsyncMock(side_effect=_mock_extractor)

    progress = []
    async def on_progress(facet, status):
        progress.append((facet, status))

    findings = await orch.run("TestCo", on_progress)

    # Should have findings from Phase 1 + Phase 2
    assert len(findings) > 0
    facets_found = {f.facet for f in findings}

    # Phase 1 facets should be present
    assert "company_profile" in facets_found or "funding" in facets_found

    # Phase 2 should have run — person_discovery found persons, then background ran
    person_findings = [f for f in findings if f.entity_type == "person"]
    assert len(person_findings) > 0

    # Progress should include discovery event
    progress_msgs = [s for _, s in progress]
    assert any("found" in s for s in progress_msgs)

    # Assembly should work
    dossier = orch.assemble("TestCo", findings)
    assert dossier["company_name"] == "TestCo"
    assert len(dossier["discovered_persons"]) > 0
    assert dossier["metadata"]["total_findings"] == len(findings)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_orchestrator.py::test_company_orchestrator_two_phase -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.services.company_orchestrator'`

- [ ] **Step 3: Implement CompanyOrchestrator**

Create `backend/app/services/company_orchestrator.py`:

```python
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
        persons = []
        for f in findings:
            if f.category == "key_person":
                persons.append({
                    "name": f.content.get("name", f.entity_name),
                    "title": f.content.get("title"),
                    "relevance_score": f.content.get("relevance_score", 0.5),
                })

        # Deduplicate by name (already deduped in facet, but across pages)
        from difflib import SequenceMatcher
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
        # Company profile (structured)
        company_profile = {}
        for f in findings:
            if f.category == "company_profile":
                company_profile.update(f.content)

        # Company narrative (keep longest per section)
        company_narrative = {}
        for f in findings:
            if f.category == "company_narrative":
                for key in ("history_summary", "mission_vision", "products_description"):
                    val = f.content.get(key)
                    if val and len(val) > len(company_narrative.get(key, "")):
                        company_narrative[key] = val

        # Discovered persons
        discovered_persons = self._extract_persons(findings)

        # Company data from SEC/funding (existing pattern)
        company_data = dict(company_profile)
        for f in findings:
            if f.entity_type == "company" and f.category not in ("company_profile", "company_narrative", "key_person"):
                company_data.update(f.content)

        # Person data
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

        # News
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
```

- [ ] **Step 4: Mock Phase 2 facets in test and run**

The test's `_mock_extractor` already handles all response models. The orchestrator creates fresh facet instances for Phase 2, so we need to patch the service constructors. Update the test to patch the services at the class level:

```python
@pytest.mark.asyncio
async def test_company_orchestrator_two_phase():
    orch = CompanyOrchestrator()

    def _patch_facet(facet):
        facet.search.search = AsyncMock(return_value=[
            {"url": "https://example.com/page", "title": "Page", "content": "Content"},
        ])
        facet.crawler._crawl_url = AsyncMock(return_value="Crawled page content.")
        facet.extractor.extract = AsyncMock(side_effect=_mock_extractor)
        facet.extractor._extract = AsyncMock(side_effect=_mock_extractor)

    for facet in orch.phase1_facets:
        _patch_facet(facet)

    # Patch Phase 2 facet constructors to return mocked instances
    original_bg = BackgroundFacet.__init__
    original_ac = AcademicFacet.__init__
    original_pt = PatentsFacet.__init__

    def patched_init(self_inner, *args, **kwargs):
        original_bg(self_inner, *args, **kwargs) if isinstance(self_inner, BackgroundFacet) else \
            original_ac(self_inner, *args, **kwargs) if isinstance(self_inner, AcademicFacet) else \
            original_pt(self_inner, *args, **kwargs)
        _patch_facet(self_inner)

    with patch.object(BackgroundFacet, '__init__', patched_init), \
         patch.object(AcademicFacet, '__init__', patched_init), \
         patch.object(PatentsFacet, '__init__', patched_init):

        progress = []
        async def on_progress(facet, status):
            progress.append((facet, status))

        findings = await orch.run("TestCo", on_progress)

    assert len(findings) > 0
    facets_found = {f.facet for f in findings}
    person_findings = [f for f in findings if f.entity_type == "person"]
    assert len(person_findings) > 0

    progress_msgs = [s for _, s in progress]
    assert any("found" in s for s in progress_msgs)

    dossier = orch.assemble("TestCo", findings)
    assert dossier["company_name"] == "TestCo"
    assert len(dossier["discovered_persons"]) > 0
    assert dossier["metadata"]["total_findings"] == len(findings)
```

Add these imports at top of test file:
```python
from unittest.mock import patch
from app.facets.background import BackgroundFacet
from app.facets.academic import AcademicFacet
from app.facets.patents import PatentsFacet
```

Run: `cd backend && python -m pytest tests/test_orchestrator.py::test_company_orchestrator_two_phase -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/company_orchestrator.py backend/tests/test_orchestrator.py
git commit -m "feat: CompanyOrchestrator with two-phase pipeline"
```

---

### Task 6: API Endpoint

**Files:**
- Modify: `backend/app/routers/investigate.py`
- Test: `backend/tests/test_api.py`

- [ ] **Step 1: Write failing test**

```python
# Add to backend/tests/test_api.py

from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock
from app.main import app

client = TestClient(app)


def test_create_company_investigation_returns_id():
    response = client.post("/investigate/company", json={"company": "Anduril Industries"})
    assert response.status_code == 200
    data = response.json()
    assert "investigation_id" in data
    assert data["status"] == "pending"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_api.py::test_create_company_investigation_returns_id -v`
Expected: FAIL with 404 (endpoint doesn't exist)

- [ ] **Step 3: Add endpoint to investigate.py**

Add these imports at the top of `backend/app/routers/investigate.py`:

```python
from app.schemas.investigation import CompanyInvestigateRequest
from app.services.company_orchestrator import CompanyOrchestrator
```

Add the new runner function after the existing `run_investigation`:

```python
async def run_company_investigation(investigation_id: str, company: str):
    investigations[investigation_id]["status"] = "running"
    progress_events = investigation_progress.setdefault(investigation_id, [])

    async def on_progress(facet: str, status: str):
        progress_events.append({"facet": facet, "status": status})

    start = time.time()
    try:
        logger.warning(f"Company investigation {investigation_id} starting for {company}")
        orchestrator = CompanyOrchestrator()
        findings = await orchestrator.run(company, on_progress)
        logger.warning(f"Company investigation {investigation_id} got {len(findings)} findings in {time.time()-start:.1f}s")
        result = orchestrator.assemble(company, findings)
        result["id"] = investigation_id
        result["status"] = "complete"
        result["metadata"]["duration_seconds"] = round(time.time() - start, 1)
        investigations[investigation_id] = result
    except Exception as e:
        logger.error(f"Company investigation {investigation_id} failed: {e}", exc_info=True)
        investigations[investigation_id]["status"] = "failed"
        investigations[investigation_id]["error"] = str(e)

    progress_events.append({"status": "complete"})
```

Add the new endpoint after `create_investigation`:

```python
@router.post("/investigate/company", response_model=InvestigateResponse)
async def create_company_investigation(req: CompanyInvestigateRequest):
    investigation_id = str(uuid.uuid4())
    investigations[investigation_id] = {
        "id": investigation_id,
        "status": "pending",
        "company_name": req.company,
    }
    asyncio.create_task(run_company_investigation(investigation_id, req.company))
    return InvestigateResponse(investigation_id=investigation_id, status="pending")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_api.py::test_create_company_investigation_returns_id -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/routers/investigate.py backend/tests/test_api.py
git commit -m "feat: POST /investigate/company endpoint with CompanyOrchestrator"
```

---

### Task 7: Report Template — Company Profile + Narrative Sections

**Files:**
- Modify: `backend/app/templates/report.html`

- [ ] **Step 1: Add company profile section to the template**

In `backend/app/templates/report.html`, after the gap warnings section (`{% endif %}` for facets_empty) and before the `{% if inv.company %}` grid-2 block, add:

```html
<!-- ===== COMPANY PROFILE (structured) ===== -->
{% if inv.company_profile %}
<div class="section">
    <div class="section-head">
        <h2>Company Profile</h2>
        <span class="tag">Overview</span>
    </div>
    <div class="section-body">
        <table class="kv-table">
            {% if inv.company_profile.founded_year is defined and inv.company_profile.founded_year %}
            <tr><th>Founded</th><td>{{ inv.company_profile.founded_year }}</td></tr>
            {% endif %}
            {% if inv.company_profile.hq_location is defined and inv.company_profile.hq_location %}
            <tr><th>Headquarters</th><td>{{ inv.company_profile.hq_location }}</td></tr>
            {% endif %}
            {% if inv.company_profile.industry is defined and inv.company_profile.industry %}
            <tr><th>Industry</th><td>{{ inv.company_profile.industry }}</td></tr>
            {% endif %}
            {% if inv.company_profile.employee_count is defined and inv.company_profile.employee_count %}
            <tr><th>Employees</th><td>~{{ "{:,}".format(inv.company_profile.employee_count) }}</td></tr>
            {% endif %}
            {% if inv.company_profile.website is defined and inv.company_profile.website %}
            <tr><th>Website</th><td><a href="{{ inv.company_profile.website }}" target="_blank">{{ inv.company_profile.website }}</a></td></tr>
            {% endif %}
        </table>
    </div>
</div>
{% endif %}
```

- [ ] **Step 2: Add company narrative section**

Right after the company profile section, add:

```html
<!-- ===== COMPANY NARRATIVE (prose) ===== -->
{% if inv.company_narrative %}
<div class="section">
    <div class="section-head">
        <h2>Company Intelligence</h2>
        <span class="tag">AI-Synthesized</span>
    </div>
    <div class="section-body" style="padding: 20px 24px;">
        {% if inv.company_narrative.history_summary is defined and inv.company_narrative.history_summary %}
        <div style="margin-bottom: 16px;">
            <div class="sub-label" style="padding: 0 0 6px 0;">Company History</div>
            <p style="font-size: 13px; line-height: 1.7; color: var(--text-secondary);">{{ inv.company_narrative.history_summary }}</p>
        </div>
        {% endif %}
        {% if inv.company_narrative.mission_vision is defined and inv.company_narrative.mission_vision %}
        <div style="margin-bottom: 16px;">
            <div class="sub-label" style="padding: 0 0 6px 0;">Mission &amp; Vision</div>
            <p style="font-size: 13px; line-height: 1.7; color: var(--text-secondary);">{{ inv.company_narrative.mission_vision }}</p>
        </div>
        {% endif %}
        {% if inv.company_narrative.products_description is defined and inv.company_narrative.products_description %}
        <div>
            <div class="sub-label" style="padding: 0 0 6px 0;">Products &amp; Services</div>
            <p style="font-size: 13px; line-height: 1.7; color: var(--text-secondary);">{{ inv.company_narrative.products_description }}</p>
        </div>
        {% endif %}
    </div>
</div>
{% endif %}
```

- [ ] **Step 3: Add discovered persons badge to header stats**

In the header-stats section, after the facets stat, add:

```html
{% if inv.metadata and inv.metadata.persons_discovered is defined %}
<div class="stat">
    <div class="stat-value">{{ inv.metadata.persons_discovered }}</div>
    <div class="stat-label">Discovered</div>
</div>
{% endif %}
```

- [ ] **Step 4: Verify template renders without errors**

Run: `cd backend && python -c "
from jinja2 import Environment, FileSystemLoader
env = Environment(loader=FileSystemLoader('app/templates'))
t = env.get_template('report.html')
html = t.render(inv={
    'company_name': 'Test', 'status': 'complete', 'findings': [], 'persons': [],
    'news': [], 'company': None,
    'company_profile': {'founded_year': 2017, 'hq_location': 'NYC', 'industry': 'Tech'},
    'company_narrative': {'history_summary': 'Founded in 2017.', 'mission_vision': 'Build great things.', 'products_description': 'Software platform.'},
    'discovered_persons': [{'name': 'Alice', 'title': 'CEO'}],
    'metadata': {'facets_completed': ['company_profile'], 'facets_empty': [], 'total_findings': 0, 'persons_discovered': 1, 'duration_seconds': 10.0},
})
assert 'Founded in 2017' in html
assert 'Company Profile' in html
assert 'Company Intelligence' in html
print('Template renders OK')
"`
Expected: `Template renders OK`

- [ ] **Step 5: Commit**

```bash
git add backend/app/templates/report.html
git commit -m "feat: report template sections for company profile and narrative"
```

---

### Task 8: Integration Test

**Files:**
- Modify: `backend/tests/test_integration.py`

- [ ] **Step 1: Write end-to-end integration test**

```python
# Add to backend/tests/test_integration.py

from app.services.company_orchestrator import CompanyOrchestrator
from app.schemas.findings import (
    CompanyProfileExtraction, CompanyNarrativeExtraction, KeyPersonExtraction,
    FundingRoundExtraction, NewsExtraction, SECFilingExtraction, PatentExtraction,
    RoleExtraction, EducationExtraction, PublicationExtraction,
)


def _mock_company_extractor(content, response_model, prompt, **kwargs):
    if response_model == CompanyProfileExtraction:
        return CompanyProfileExtraction(founded_year=2017, hq_location="Costa Mesa, CA", industry="Defense Tech", confidence=0.8)
    if response_model == CompanyNarrativeExtraction:
        return CompanyNarrativeExtraction(
            history_summary="Anduril was founded in 2017 by Palmer Luckey and a team of former Palantir engineers.",
            mission_vision="Transform defense capabilities with autonomous systems and AI.",
            products_description="Lattice OS, Ghost drone, Sentry Tower, and Anvil interceptor.",
            confidence=0.7,
        )
    if response_model == list[KeyPersonExtraction]:
        return [
            KeyPersonExtraction(name="Palmer Luckey", title="Founder", relevance_score=1.0, confidence=0.9),
            KeyPersonExtraction(name="Brian Schimpf", title="CEO", relevance_score=0.95, confidence=0.85),
        ]
    if response_model == list[FundingRoundExtraction]:
        return [FundingRoundExtraction(round_type="Series G", amount_usd=2_500_000_000, confidence=0.8)]
    if response_model == list[NewsExtraction]:
        return [NewsExtraction(headline="Anduril raises $2.5B", sentiment="positive", confidence=0.7)]
    if response_model == SECFilingExtraction:
        return SECFilingExtraction(cik="0001878888", form_type="D", confidence=0.8)
    if response_model == list[PatentExtraction]:
        return [PatentExtraction(title="Lattice Mesh", patent_number="US12570400", confidence=0.8)]
    if response_model == list[RoleExtraction]:
        return [RoleExtraction(title="Founder", company="Anduril Industries", start_year=2017, confidence=0.85)]
    if response_model == list[EducationExtraction]:
        return [EducationExtraction(institution="Cal State Long Beach", confidence=0.7)]
    if response_model == list[PublicationExtraction]:
        return [PublicationExtraction(title="VR Paper", journal="Convergence", year=2020, confidence=0.6)]
    return []


def _patch_all_facets(facets):
    for facet in facets:
        facet.search.search = AsyncMock(return_value=[
            {"url": "https://example.com/page", "title": "Result", "content": "Content about company"},
        ])
        facet.crawler._crawl_url = AsyncMock(return_value="# Page content\nDetailed information here.")
        facet.extractor.extract = AsyncMock(side_effect=_mock_company_extractor)
        facet.extractor._extract = AsyncMock(side_effect=_mock_company_extractor)


@pytest.mark.asyncio
async def test_company_deep_dive_end_to_end():
    orch = CompanyOrchestrator()
    _patch_all_facets(orch.phase1_facets)

    # Patch Phase 2 facet constructors
    from app.facets.background import BackgroundFacet
    from app.facets.academic import AcademicFacet
    from app.facets.patents import PatentsFacet

    original_inits = {
        BackgroundFacet: BackgroundFacet.__init__,
        AcademicFacet: AcademicFacet.__init__,
        PatentsFacet: PatentsFacet.__init__,
    }

    def make_patched_init(cls):
        def patched_init(self_inner, *args, **kwargs):
            original_inits[cls](self_inner, *args, **kwargs)
            _patch_all_facets([self_inner])
        return patched_init

    with patch.object(BackgroundFacet, '__init__', make_patched_init(BackgroundFacet)), \
         patch.object(AcademicFacet, '__init__', make_patched_init(AcademicFacet)), \
         patch.object(PatentsFacet, '__init__', make_patched_init(PatentsFacet)):

        progress = []
        async def on_progress(facet, status):
            progress.append((facet, status))

        findings = await orch.run("Anduril Industries", on_progress)

    # Verify two-phase execution
    assert len(findings) > 0
    facets = {f.facet for f in findings}
    assert "company_profile" in facets
    assert "funding" in facets

    # Verify person discovery worked
    persons = [f for f in findings if f.category == "key_person"]
    assert len(persons) >= 2
    person_names = {f.entity_name for f in persons}
    assert "Palmer Luckey" in person_names

    # Verify Phase 2 ran for discovered persons
    bg_findings = [f for f in findings if f.facet == "background"]
    assert len(bg_findings) > 0

    # Verify assembly
    dossier = orch.assemble("Anduril Industries", findings)
    assert dossier["company_name"] == "Anduril Industries"
    assert dossier["company_profile"]["founded_year"] == 2017
    assert "Anduril was founded" in dossier["company_narrative"]["history_summary"]
    assert len(dossier["discovered_persons"]) >= 2
    assert len(dossier["persons"]) >= 2
    assert dossier["metadata"]["persons_discovered"] >= 2
    assert dossier["metadata"]["total_findings"] == len(findings)

    # Verify person data populated from Phase 2
    palmer = next(p for p in dossier["persons"] if p["full_name"] == "Palmer Luckey")
    assert len(palmer["roles"]) > 0
```

- [ ] **Step 2: Run test**

Run: `cd backend && python -m pytest tests/test_integration.py::test_company_deep_dive_end_to_end -v`
Expected: PASS

- [ ] **Step 3: Run all tests to verify no regressions**

Run: `cd backend && python -m pytest -v`
Expected: ALL PASS

- [ ] **Step 4: Commit**

```bash
git add backend/tests/test_integration.py
git commit -m "test: end-to-end integration test for company deep-dive pipeline"
```

---

### Task Summary

| Task | Component | Files | Type |
|------|-----------|-------|------|
| 1 | Extraction models + request schema | schemas/findings.py, schemas/investigation.py | Schema |
| 2 | CompanyProfileFacet | facets/company_profile.py | New facet |
| 3 | PersonDiscoveryFacet | facets/person_discovery.py | New facet |
| 4 | Merger category matchers | services/merger.py | Modify |
| 5 | CompanyOrchestrator | services/company_orchestrator.py | New orchestrator |
| 6 | API endpoint | routers/investigate.py | Modify |
| 7 | Report template sections | templates/report.html | Modify |
| 8 | Integration test | tests/test_integration.py | Test |
