"""Test facets with mocked services."""
import pytest
from unittest.mock import AsyncMock
from app.facets.sec import SECFacet
from app.facets.background import BackgroundFacet
from app.facets.academic import AcademicFacet
from app.facets.patents import PatentsFacet
from app.facets.funding import FundingFacet
from app.facets.news import NewsFacet
from app.schemas.findings import (
    SECFilingExtraction, RoleExtraction, EducationExtraction,
    PublicationExtraction, PatentExtraction, FundingRoundExtraction, NewsExtraction,
)


@pytest.mark.asyncio
async def test_sec_facet_produces_findings():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"title": "Form D - Acme", "url": "https://sec.gov/acme", "content": "Acme Corp filed Form D"},
    ])
    crawler = AsyncMock()
    crawler.crawl_many = AsyncMock(return_value=["# Form D\nIssuer: Acme\nCIK: 0001234567"])
    extractor = AsyncMock()
    extractor.extract = AsyncMock(return_value=SECFilingExtraction(
        cik="0001234567", officers=["John Doe"], offering_amount=2_000_000, exemption_type="506(b)", investor_count=12,
    ))

    progress_calls = []
    async def on_progress(facet, status): progress_calls.append((facet, status))

    facet = SECFacet(search=search, crawler=crawler, extractor=extractor)
    findings = await facet.run("Acme Corp", ["John Doe"], on_progress)
    assert len(findings) >= 1
    assert findings[0].facet == "sec"
    assert "searching" in [s for _, s in progress_calls]
    assert "done" in [s for _, s in progress_calls]


@pytest.mark.asyncio
async def test_sec_facet_returns_empty_on_no_results():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[])
    facet = SECFacet(search=search, crawler=AsyncMock(), extractor=AsyncMock())
    findings = await facet.run("Unknown Corp", [], AsyncMock())
    assert findings == []


@pytest.mark.asyncio
async def test_background_facet():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://bio.com/jd", "content": "John Doe is CEO of Acme since 2020. MIT."},
    ])
    crawler = AsyncMock()
    crawler.crawl_many = AsyncMock(return_value=["John Doe CEO of Acme Corp since 2020. MIT BS CS 2015."])
    extractor = AsyncMock()
    extractor.extract = AsyncMock(side_effect=[
        [RoleExtraction(title="CEO", company="Acme Corp", start_year=2020)],
        [EducationExtraction(institution="MIT", degree="BS", field="CS", year=2015)],
    ])
    facet = BackgroundFacet(search=search, crawler=crawler, extractor=extractor)
    findings = await facet.run("Acme Corp", ["John Doe"], AsyncMock())
    assert len(findings) == 2
    assert findings[0].category == "role"
    assert findings[1].category == "education"


@pytest.mark.asyncio
async def test_academic_facet():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://scholar.com/jd", "content": "John Doe published in Nature 2023."},
    ])
    crawler = AsyncMock()
    crawler.crawl_many = AsyncMock(return_value=["John Doe. Nature 2023. Cited 50 times."])
    extractor = AsyncMock()
    extractor.extract = AsyncMock(return_value=[
        PublicationExtraction(title="AI Paper", journal="Nature", year=2023, citations=50),
    ])
    facet = AcademicFacet(search=search, crawler=crawler, extractor=extractor)
    findings = await facet.run("Acme", ["John Doe"], AsyncMock())
    assert len(findings) == 1
    assert findings[0].category == "publication"


@pytest.mark.asyncio
async def test_patents_facet():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://patents.com/p1", "content": "Patent US1234567 by John Doe."},
    ])
    crawler = AsyncMock()
    crawler.crawl_many = AsyncMock(return_value=["Patent US1234567: Widget Optimizer"])
    extractor = AsyncMock()
    extractor.extract = AsyncMock(return_value=[
        PatentExtraction(title="Widget Optimizer", patent_number="US1234567"),
    ])
    facet = PatentsFacet(search=search, crawler=crawler, extractor=extractor)
    findings = await facet.run("Acme", ["John Doe"], AsyncMock())
    assert len(findings) == 1
    assert findings[0].category == "patent"


@pytest.mark.asyncio
async def test_funding_facet():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://tc.com/acme", "content": "Acme raised $2M seed round."},
    ])
    crawler = AsyncMock()
    crawler.crawl_many = AsyncMock(return_value=["Acme Corp raised $2M from VC Partners."])
    extractor = AsyncMock()
    extractor.extract = AsyncMock(return_value=[
        FundingRoundExtraction(round_type="Seed", amount_usd=2_000_000, investors=["VC Partners"]),
    ])
    facet = FundingFacet(search=search, crawler=crawler, extractor=extractor)
    findings = await facet.run("Acme Corp", [], AsyncMock())
    assert len(findings) == 1
    assert findings[0].category == "funding_round"


@pytest.mark.asyncio
async def test_news_facet():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://news.com/acme", "content": "Acme Corp launches new product."},
    ])
    crawler = AsyncMock()
    crawler.crawl_many = AsyncMock(return_value=["Acme Corp launched its widget platform today."])
    extractor = AsyncMock()
    extractor.extract = AsyncMock(return_value=[
        NewsExtraction(headline="Acme launches widget platform", sentiment="positive"),
    ])
    facet = NewsFacet(search=search, crawler=crawler, extractor=extractor)
    findings = await facet.run("Acme Corp", ["John Doe"], AsyncMock())
    assert len(findings) == 1
    assert findings[0].category == "news_article"
