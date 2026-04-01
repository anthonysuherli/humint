"""Test facets with mocked services."""
import asyncio
import pytest
from unittest.mock import AsyncMock
from app.facets.sec import SECFacet
from app.facets.background import BackgroundFacet
from app.facets.academic import AcademicFacet
from app.facets.patents import PatentsFacet
from app.facets.funding import FundingFacet
from app.facets.news import NewsFacet
from app.facets.base import BaseFacet
from app.services.query_engine import QueryStrategy, QueryEngine
from app.services.merger import FindingMerger
from app.schemas.findings import (
    SECFilingExtraction, RoleExtraction, EducationExtraction,
    PublicationExtraction, PatentExtraction, FundingRoundExtraction, NewsExtraction,
    FindingCreate,
)


def _make_facet(facet_cls, extractor_return, query_engine_results=None):
    """Helper to build a facet with mocked services."""
    query_engine = AsyncMock(spec=QueryEngine)
    query_engine.run = AsyncMock(return_value=query_engine_results or [
        {"url": "https://example.com/page", "title": "Test", "content": "test content", "_source_query": "test query"},
    ])
    crawler = AsyncMock()
    crawler.crawl_many = AsyncMock(return_value=["# Page content\nSome crawled text."])
    extractor = AsyncMock()
    extractor.extract = AsyncMock(return_value=extractor_return)

    facet = facet_cls(crawler=crawler, extractor=extractor, query_engine=query_engine)
    return facet


@pytest.mark.asyncio
async def test_sec_facet_has_strategies():
    facet = SECFacet()
    strategies = facet.query_strategies()
    assert len(strategies) == 5
    p1 = [s for s in strategies if s.priority == 1]
    assert len(p1) >= 1


@pytest.mark.asyncio
async def test_sec_facet_produces_findings():
    facet = _make_facet(SECFacet, SECFilingExtraction(
        cik="0001234567", officers=["John Doe"], offering_amount=2_000_000,
        exemption_type="506(b)", investor_count=12, confidence=0.85,
    ))
    progress_calls = []
    async def on_progress(f, s): progress_calls.append((f, s))
    findings = await facet.run("Acme Corp", ["John Doe"], on_progress)
    assert len(findings) >= 1
    assert findings[0].facet == "sec"
    assert "searching" in [s for _, s in progress_calls]
    assert "done" in [s for _, s in progress_calls]


@pytest.mark.asyncio
async def test_sec_facet_returns_empty_on_no_results():
    query_engine = AsyncMock(spec=QueryEngine)
    query_engine.run = AsyncMock(return_value=[])
    facet = SECFacet(query_engine=query_engine)
    findings = await facet.run("Unknown Corp", [], AsyncMock())
    assert findings == []


@pytest.mark.asyncio
async def test_background_facet():
    facet = _make_facet(BackgroundFacet, None)
    facet.extractor.extract = AsyncMock(side_effect=[
        [RoleExtraction(title="CEO", company="Acme Corp", start_year=2020, confidence=0.9)],
        [EducationExtraction(institution="MIT", degree="BS", field="CS", year=2015, confidence=0.8)],
    ])
    findings = await facet.run("Acme Corp", ["John Doe"], AsyncMock())
    assert len(findings) == 2
    assert findings[0].category == "role"
    assert findings[1].category == "education"


@pytest.mark.asyncio
async def test_academic_facet():
    facet = _make_facet(AcademicFacet, [
        PublicationExtraction(title="AI Paper", journal="Nature", year=2023, citations=50, confidence=0.75),
    ])
    findings = await facet.run("Acme", ["John Doe"], AsyncMock())
    assert len(findings) == 1
    assert findings[0].category == "publication"


@pytest.mark.asyncio
async def test_patents_facet():
    facet = _make_facet(PatentsFacet, [
        PatentExtraction(title="Widget Optimizer", patent_number="US1234567", confidence=0.8),
    ])
    findings = await facet.run("Acme", ["John Doe"], AsyncMock())
    assert len(findings) == 1
    assert findings[0].category == "patent"


@pytest.mark.asyncio
async def test_funding_facet():
    facet = _make_facet(FundingFacet, [
        FundingRoundExtraction(round_type="Seed", amount_usd=2_000_000, investors=["VC Partners"], confidence=0.9),
    ])
    findings = await facet.run("Acme Corp", [], AsyncMock())
    assert len(findings) == 1
    assert findings[0].category == "funding_round"


@pytest.mark.asyncio
async def test_news_facet():
    facet = _make_facet(NewsFacet, [
        NewsExtraction(headline="Acme launches widget platform", sentiment="positive", confidence=0.7),
    ])
    findings = await facet.run("Acme Corp", ["John Doe"], AsyncMock())
    assert len(findings) == 1
    assert findings[0].category == "news_article"


@pytest.mark.asyncio
async def test_findings_have_provenance():
    facet = _make_facet(FundingFacet, [
        FundingRoundExtraction(round_type="Seed", amount_usd=2_000_000, confidence=0.9),
    ])
    findings = await facet.run("Acme", [], AsyncMock())
    assert findings[0].source_url is not None
    assert findings[0].provenance_chain is not None
    assert len(findings[0].provenance_chain) >= 1
