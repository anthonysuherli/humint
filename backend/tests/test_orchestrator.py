"""Test orchestrator fan-out and assembly."""
import pytest
from unittest.mock import AsyncMock
from app.services.orchestrator import Orchestrator
from app.schemas.findings import FindingCreate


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
