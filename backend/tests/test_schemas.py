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


# Phase 2: Confidence on extraction models + provenance on FindingCreate
def test_all_extraction_models_have_confidence():
    """Verify all extraction models have confidence field with None default."""
    models = [
        RoleExtraction(title="CEO"),
        EducationExtraction(institution="MIT"),
        PatentExtraction(title="Widget"),
        PublicationExtraction(title="Paper"),
        FundingRoundExtraction(),
        NewsExtraction(headline="News"),
        SECFilingExtraction(),
    ]
    for m in models:
        assert hasattr(m, "confidence"), f"{type(m).__name__} missing confidence"
        assert m.confidence is None  # default is None (LLM fills it)


def test_confidence_accepts_float():
    """Verify extraction models accept confidence float values."""
    role = RoleExtraction(title="CEO", confidence=0.85)
    assert role.confidence == 0.85


def test_finding_create_provenance_fields():
    """Verify FindingCreate has all provenance fields."""
    f = FindingCreate(
        entity_type="company",
        entity_name="Acme",
        facet="sec",
        category="sec_filing",
        content={"cik": "123"},
        source_url="https://sec.gov/acme",
        source_query='"Acme" SEC EDGAR Form D filing',
        confidence=0.85,
        extraction_method="crawl4ai_llm",
        extraction_model="claude-opus-4",
        is_from_snippet=False,
        provenance_chain=[{"url": "https://sec.gov/acme", "query": "Acme SEC", "timestamp": "2026-04-01T12:00:00"}],
    )
    assert f.source_query == '"Acme" SEC EDGAR Form D filing'
    assert f.extraction_model == "claude-opus-4"
    assert f.is_from_snippet is False
    assert len(f.provenance_chain) == 1


def test_finding_create_provenance_defaults():
    """Verify FindingCreate provenance fields have correct defaults."""
    f = FindingCreate(
        entity_type="company", entity_name="Acme",
        facet="sec", category="sec_filing", content={},
    )
    assert f.source_query is None
    assert f.extraction_model is None
    assert f.is_from_snippet is False
    assert f.provenance_chain is None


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
