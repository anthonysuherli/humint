from pydantic import BaseModel


class InvestigateRequest(BaseModel):
    company: str
    persons: list[str]


class CompanyInvestigateRequest(BaseModel):
    company: str


class InvestigateResponse(BaseModel):
    investigation_id: str
    status: str


class CompanyResult(BaseModel):
    legal_name: str | None = None
    state: str | None = None
    formation_date: str | None = None
    business_type: str | None = None
    registration_status: str | None = None
    funding_total: float | None = None
    latest_round: str | None = None
    investors: list[str] | None = None
    sec_cik: str | None = None
    offering_amount: float | None = None
    exemption_type: str | None = None


class PersonResult(BaseModel):
    full_name: str
    roles: list[dict] | None = None
    education: list[dict] | None = None
    patents: list[dict] | None = None
    publications: list[dict] | None = None


class NewsItemResult(BaseModel):
    headline: str
    summary: str | None = None
    source: str | None = None
    source_url: str | None = None
    published_date: str | None = None
    sentiment: str | None = None


class FindingResult(BaseModel):
    entity_type: str
    entity_name: str
    facet: str
    category: str
    content: dict
    source_url: str | None = None
    confidence: float
    extraction_method: str


class InvestigationMetadata(BaseModel):
    facets_completed: list[str]
    facets_empty: list[str]
    total_findings: int
    duration_seconds: float


class InvestigationResult(BaseModel):
    id: str
    status: str
    company_name: str
    company: CompanyResult | None = None
    persons: list[PersonResult] = []
    news: list[NewsItemResult] = []
    findings: list[FindingResult] = []
    metadata: InvestigationMetadata | None = None
