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
