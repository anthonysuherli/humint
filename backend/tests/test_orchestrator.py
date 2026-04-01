"""Test orchestrator fan-out and assembly."""
import pytest
from unittest.mock import AsyncMock, patch
from app.services.orchestrator import Orchestrator
from app.services.company_orchestrator import CompanyOrchestrator
from app.facets.background import BackgroundFacet
from app.facets.academic import AcademicFacet
from app.facets.patents import PatentsFacet
from app.schemas.findings import (
    FindingCreate,
    CompanyProfileExtraction, CompanyNarrativeExtraction, KeyPersonExtraction,
    FundingRoundExtraction, NewsExtraction, SECFilingExtraction, PatentExtraction,
    RoleExtraction, EducationExtraction, PublicationExtraction,
)


def _make_finding(facet: str, category: str, entity_type: str = "company", entity_name: str = "Acme") -> FindingCreate:
    return FindingCreate(
        entity_type=entity_type, entity_name=entity_name,
        facet=facet, category=category, content={"test": True},
        source_url="https://example.com", confidence=0.8,
        extraction_method="crawl4ai_llm",
    )


@pytest.mark.asyncio
async def test_orchestrator_runs_all_facets():
    mock_facet = AsyncMock()
    mock_facet.run = AsyncMock(return_value=[_make_finding("sec", "sec_filing")])
    mock_facet.name = "sec"

    orchestrator = Orchestrator(facets=[mock_facet])
    findings = await orchestrator.run("Acme Corp", ["John Doe"], AsyncMock())
    assert len(findings) == 1
    mock_facet.run.assert_called_once()


@pytest.mark.asyncio
async def test_orchestrator_continues_on_facet_failure():
    good_facet = AsyncMock()
    good_facet.run = AsyncMock(return_value=[_make_finding("sec", "sec_filing")])
    good_facet.name = "sec"

    bad_facet = AsyncMock()
    bad_facet.run = AsyncMock(side_effect=Exception("Facet crashed"))
    bad_facet.name = "background"

    orchestrator = Orchestrator(facets=[good_facet, bad_facet])
    findings = await orchestrator.run("Acme Corp", ["John Doe"], AsyncMock())
    assert len(findings) == 1


@pytest.mark.asyncio
async def test_orchestrator_assembles_company():
    findings = [
        _make_finding("sec", "sec_filing"),
        _make_finding("funding", "funding_round"),
    ]
    orchestrator = Orchestrator(facets=[])
    result = orchestrator.assemble("Acme Corp", ["John Doe"], findings)
    assert result["company_name"] == "Acme Corp"
    assert len(result["findings"]) == 2
    assert "sec" in result["metadata"]["facets_completed"]
    assert "funding" in result["metadata"]["facets_completed"]


@pytest.mark.asyncio
async def test_orchestrator_flags_empty_facets():
    findings = [_make_finding("sec", "sec_filing")]
    orchestrator = Orchestrator(facets=[])
    orchestrator.all_facet_names = ["sec", "background", "academic", "patents", "funding", "news"]
    result = orchestrator.assemble("Acme Corp", ["John Doe"], findings)
    assert "background" in result["metadata"]["facets_empty"]


# --- CompanyOrchestrator two-phase tests ---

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


def _patch_facet(facet):
    facet.search.search = AsyncMock(return_value=[
        {"url": "https://example.com/page", "title": "Page", "content": "Content"},
    ])
    facet.crawler._crawl_url = AsyncMock(return_value="Crawled page content about the company and its people.")
    facet.extractor.extract = AsyncMock(side_effect=_mock_extractor)
    facet.extractor._extract = AsyncMock(side_effect=_mock_extractor)


@pytest.mark.asyncio
async def test_company_orchestrator_two_phase():
    orch = CompanyOrchestrator()

    for facet in orch.phase1_facets:
        _patch_facet(facet)

    original_inits = {
        BackgroundFacet: BackgroundFacet.__init__,
        AcademicFacet: AcademicFacet.__init__,
        PatentsFacet: PatentsFacet.__init__,
    }

    def make_patched_init(cls):
        def patched_init(self_inner, *args, **kwargs):
            original_inits[cls](self_inner, *args, **kwargs)
            _patch_facet(self_inner)
        return patched_init

    with patch.object(BackgroundFacet, '__init__', make_patched_init(BackgroundFacet)), \
         patch.object(AcademicFacet, '__init__', make_patched_init(AcademicFacet)), \
         patch.object(PatentsFacet, '__init__', make_patched_init(PatentsFacet)):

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
