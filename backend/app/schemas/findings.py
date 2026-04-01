from pydantic import BaseModel


class RoleExtraction(BaseModel):
    title: str
    company: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    description: str | None = None
    confidence: float | None = None


class EducationExtraction(BaseModel):
    institution: str
    degree: str | None = None
    field: str | None = None
    year: int | None = None
    confidence: float | None = None


class PatentExtraction(BaseModel):
    title: str
    patent_number: str | None = None
    date: str | None = None
    classification: str | None = None
    co_inventors: list[str] | None = None
    confidence: float | None = None


class PublicationExtraction(BaseModel):
    title: str
    journal: str | None = None
    year: int | None = None
    citations: int | None = None
    co_authors: list[str] | None = None
    confidence: float | None = None


class FundingRoundExtraction(BaseModel):
    round_type: str | None = None
    amount_usd: float | None = None
    date: str | None = None
    investors: list[str] | None = None
    valuation: float | None = None
    confidence: float | None = None


class NewsExtraction(BaseModel):
    headline: str
    summary: str | None = None
    source: str | None = None
    published_date: str | None = None
    sentiment: str | None = None
    confidence: float | None = None


class SECFilingExtraction(BaseModel):
    cik: str | None = None
    officers: list[str] | None = None
    offering_amount: float | None = None
    exemption_type: str | None = None
    investor_count: int | None = None
    form_type: str | None = None
    filing_date: str | None = None
    confidence: float | None = None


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


class FindingCreate(BaseModel):
    entity_type: str
    entity_name: str
    facet: str
    category: str
    content: dict
    source_url: str | None = None
    source_query: str | None = None
    confidence: float = 0.0
    extraction_method: str = "tavily_summary"
    extraction_model: str | None = None
    is_from_snippet: bool = False
    provenance_chain: list[dict] | None = None
