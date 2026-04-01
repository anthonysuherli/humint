"""End-to-end integration test: company name → deduplicated findings with provenance."""
import pytest
from unittest.mock import AsyncMock, patch
from app.services.orchestrator import Orchestrator
from app.schemas.findings import (
    SECFilingExtraction, RoleExtraction, EducationExtraction,
    FundingRoundExtraction, NewsExtraction, PublicationExtraction, PatentExtraction,
)


def _mock_tavily_search(query, **kwargs):
    """Return plausible search results for any query."""
    return [
        {"url": f"https://example.com/{hash(query) % 1000}", "title": f"Result for {query[:30]}", "content": f"Content about {query[:30]}"},
        {"url": f"https://example.com/{(hash(query) + 1) % 1000}", "title": f"Result 2 for {query[:30]}", "content": f"More about {query[:30]}"},
    ]


def _mock_extractor(content, response_model, prompt, **kwargs):
    """Return plausible extraction results based on response model."""
    if response_model == SECFilingExtraction:
        return SECFilingExtraction(cik="0001234567", officers=["Jane Smith"], offering_amount=5_000_000, confidence=0.8)
    if response_model == list[RoleExtraction]:
        return [RoleExtraction(title="CTO", company="TestCo", start_year=2020, confidence=0.85)]
    if response_model == list[EducationExtraction]:
        return [EducationExtraction(institution="Stanford", degree="PhD", field="CS", year=2018, confidence=0.9)]
    if response_model == list[FundingRoundExtraction]:
        return [FundingRoundExtraction(round_type="Seed", amount_usd=5_000_000, investors=["Sequoia"], confidence=0.75)]
    if response_model == list[NewsExtraction]:
        return [NewsExtraction(headline="TestCo raises seed round", sentiment="positive", confidence=0.7)]
    if response_model == list[PublicationExtraction]:
        return [PublicationExtraction(title="ML Paper", journal="NeurIPS", year=2022, confidence=0.65)]
    if response_model == list[PatentExtraction]:
        return [PatentExtraction(title="Widget Patent", patent_number="US9999999", confidence=0.8)]
    return []


@pytest.mark.asyncio
async def test_full_pipeline_produces_findings_with_provenance():
    orchestrator = Orchestrator()

    # Mock all external calls on each facet's service instances
    for facet in orchestrator.facets:
        # Mock the search service's search method
        facet.search.search = AsyncMock(side_effect=_mock_tavily_search)

        # Mock the crawler's internal crawl method
        facet.crawler._crawl_url = AsyncMock(return_value="# Crawled page content\nSome data here.")

        # Mock the extractor's extract and _extract methods
        facet.extractor.extract = AsyncMock(side_effect=_mock_extractor)
        facet.extractor._extract = AsyncMock(side_effect=_mock_extractor)

    progress = []
    async def on_progress(facet, status):
        progress.append((facet, status))

    findings = await orchestrator.run("TestCo", ["Jane Smith"], on_progress)

    # Should have findings from multiple facets
    assert len(findings) > 0, "Expected at least one finding"
    facets_found = {f.facet for f in findings}
    assert len(facets_found) >= 2, f"Expected findings from multiple facets, got: {facets_found}"

    # All findings should have provenance
    for f in findings:
        assert f.confidence > 0, f"Finding {f.category} has zero confidence"
        assert f.extraction_method == "crawl4ai_llm" or f.is_from_snippet, \
            f"Finding {f.category} missing extraction method or snippet flag"

    # Progress callbacks should show all facets
    facets_in_progress = {name for name, _ in progress}
    assert len(facets_in_progress) >= 2, f"Expected progress from multiple facets, got: {facets_in_progress}"

    # Assembly should work
    dossier = orchestrator.assemble("TestCo", ["Jane Smith"], findings)
    assert dossier["company_name"] == "TestCo"
    assert dossier["metadata"]["total_findings"] == len(findings)


# ---------------------------------------------------------------------------
# Company deep-dive end-to-end test (Task 8)
# ---------------------------------------------------------------------------

from app.services.company_orchestrator import CompanyOrchestrator
from app.facets.background import BackgroundFacet
from app.facets.academic import AcademicFacet
from app.facets.patents import PatentsFacet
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
        facet.crawler._crawl_url = AsyncMock(return_value="# Page content\nDetailed information here about the company and people.")
        facet.extractor.extract = AsyncMock(side_effect=_mock_company_extractor)
        facet.extractor._extract = AsyncMock(side_effect=_mock_company_extractor)


@pytest.mark.asyncio
async def test_company_deep_dive_end_to_end():
    orch = CompanyOrchestrator()
    _patch_all_facets(orch.phase1_facets)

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
