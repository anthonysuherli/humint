"""Test Pydantic schemas validate correctly."""
from app.schemas.investigation import InvestigateRequest, InvestigateResponse, InvestigationResult
from app.schemas.findings import (
    RoleExtraction, EducationExtraction, PatentExtraction,
    PublicationExtraction, FundingRoundExtraction, NewsExtraction,
    SECFilingExtraction, FindingCreate,
)


def test_investigate_request_valid():
    req = InvestigateRequest(company="Acme Corp", persons=["John Doe"])
    assert req.company == "Acme Corp"
    assert req.persons == ["John Doe"]


def test_investigate_request_requires_company():
    import pytest
    with pytest.raises(Exception):
        InvestigateRequest(persons=["John Doe"])


def test_investigate_response():
    resp = InvestigateResponse(
        investigation_id="550e8400-e29b-41d4-a716-446655440000",
        status="pending",
    )
    assert resp.status == "pending"


def test_role_extraction():
    role = RoleExtraction(title="CEO", company="Acme Corp", start_year=2020)
    assert role.title == "CEO"


def test_education_extraction():
    edu = EducationExtraction(institution="MIT", degree="BS", field="CS")
    assert edu.institution == "MIT"


def test_patent_extraction():
    pat = PatentExtraction(title="Widget", patent_number="US1234567")
    assert pat.title == "Widget"


def test_publication_extraction():
    pub = PublicationExtraction(title="Paper", journal="Nature", year=2023)
    assert pub.title == "Paper"


def test_funding_round_extraction():
    fr = FundingRoundExtraction(round_type="Seed", amount_usd=1_000_000)
    assert fr.round_type == "Seed"


def test_news_extraction():
    news = NewsExtraction(headline="Acme raises $1M", sentiment="positive")
    assert news.sentiment == "positive"


def test_sec_filing_extraction():
    sec = SECFilingExtraction(cik="0001234567", offering_amount=2_000_000)
    assert sec.cik == "0001234567"


def test_finding_create():
    f = FindingCreate(
        entity_type="person",
        entity_name="John Doe",
        facet="background",
        category="role",
        content={"title": "CEO"},
        source_url="https://example.com",
        confidence=0.85,
        extraction_method="crawl4ai_llm",
    )
    assert f.facet == "background"
