# Company Deep-Dive Pipeline Design

## Overview

A new `POST /investigate/company` endpoint that accepts only a company name, automatically discovers key persons, and produces a comprehensive dossier covering company intelligence and full-background person profiles.

## Motivation

The current pipeline requires the caller to know person names upfront. This new flow removes that friction: given just "Anduril Industries", the system discovers Palmer Luckey, Brian Schimpf, etc. on its own, then deep-dives each one.

## Architecture

Two-phase sequential pipeline. Phase 1 gathers company intelligence and discovers key persons in parallel. Phase 2 uses discovered names to run full-background person deep-dives in parallel.

```
POST /investigate/company {"company": "Anduril Industries"}
  │
  ▼
Phase 1 (parallel):
  ├─ CompanyProfileFacet   → structured + narrative company data
  ├─ PersonDiscoveryFacet  → top 5 key persons (name, title)
  ├─ FundingFacet          → funding rounds (existing, persons=[])
  ├─ SECFacet              → SEC filings (existing, persons=[])
  ├─ NewsFacet             → news articles (existing, persons=[])
  └─ PatentsFacet          → company patents (existing, persons=[])
  │
  ▼ extract discovered person names
  │
Phase 2 (parallel, per person × 5):
  ├─ BackgroundFacet       → full career + education per person
  ├─ AcademicFacet         → publications per person
  └─ PatentsFacet          → person-specific patents
  │
  ▼ merge all findings
  │
CompanyOrchestrator.assemble()
  │
  ▼
GET /investigate/{id}/report → HTML dossier
```

## New Components

### 1. CompanyProfileFacet

**File:** `backend/app/facets/company_profile.py`

**Purpose:** Extract structured company metadata and narrative prose about history, mission/vision, and products.

**Query strategies:**

| Template | Priority | Notes |
|----------|----------|-------|
| `"{company}" about history founded mission` | 1 | Company overview pages |
| `"{company}" products services platform technology` | 1 | Product info |
| `"{company}" vision strategy roadmap future` | 2 | Forward-looking narrative |
| `"{company}" headquarters employees company size` | 2 | Operational facts |
| `"{company}" Wikipedia` | 3 | site:en.wikipedia.org |

**Extraction models:**

`CompanyProfileExtraction` (structured):
- `founded_year: int | None`
- `hq_location: str | None`
- `employee_count: int | None`
- `industry: str | None`
- `website: str | None`
- `confidence: float`

`CompanyNarrativeExtraction` (prose):
- `history_summary: str | None` — 2-3 sentence company history
- `mission_vision: str | None` — mission and vision statement or summary
- `products_description: str | None` — key products and services
- `confidence: float`

**FindingCreate output:**
- category `"company_profile"` → structured fields in content dict
- category `"company_narrative"` → prose blocks in content dict
- entity_type: `"company"`, facet: `"company_profile"`

**LLM prompts:**

Profile prompt: "Extract factual company information for '{company}'. Include founding year, headquarters location, approximate employee count, industry classification, and official website URL."

Narrative prompt: "Write concise summaries about '{company}' based on the following text. For each section, write 2-3 sentences maximum. Sections: (1) Company History — founding story and key milestones. (2) Mission & Vision — what the company aims to achieve. (3) Products & Services — what the company builds or sells."

### 2. PersonDiscoveryFacet

**File:** `backend/app/facets/person_discovery.py`

**Purpose:** Identify the top 5 key persons (founders, C-suite executives) associated with the company.

**Query strategies:**

| Template | Priority | Notes |
|----------|----------|-------|
| `"{company}" founders CEO CTO executives leadership team` | 1 | Leadership pages |
| `"{company}" co-founder chief officer management` | 1 | Titles |
| `"{company}" board of directors advisory` | 2 | Board members |
| `"{company}" Crunchbase people` | 2 | site:crunchbase.com |
| `"{company}" LinkedIn company` | 3 | site:linkedin.com |

**Extraction model:**

`KeyPersonExtraction`:
- `name: str` — full name
- `title: str | None` — most recent title at the company
- `relevance_score: float` — 0.0-1.0, how central this person is (founders/CEO = high)
- `confidence: float`

**LLM prompt:** "Identify key people associated with '{company}'. Focus on founders, co-founders, CEO, CTO, COO, and other C-suite executives. For each person, provide their full name, their title at the company, and a relevance score from 0 to 1 (1 = founder/CEO, 0.5 = VP/director). Return up to 8 persons, ranked by relevance."

**Post-processing:**
- Deduplicate by fuzzy name matching (threshold 0.85)
- Sort by relevance_score descending
- Take top 5
- Return as FindingCreate with category `"key_person"`, entity_type `"person"`

### 3. CompanyOrchestrator

**File:** `backend/app/services/company_orchestrator.py`

**Purpose:** Manage two-phase execution, shared semaphores, and final assembly.

```python
class CompanyOrchestrator:
    def __init__(self):
        self.phase1_facets = [
            CompanyProfileFacet(),
            PersonDiscoveryFacet(),
            FundingFacet(),
            SECFacet(),
            NewsFacet(),
            PatentsFacet(),
        ]
        self.merger = FindingMerger()
        self.crawl_semaphore = Semaphore(settings.max_concurrent_crawls)
        self.extraction_semaphore = Semaphore(settings.max_concurrent_extractions)

    async def run(self, company, on_progress) -> list[FindingCreate]:
        # Phase 1: company intel + person discovery
        phase1_results = await gather(*[
            safe_run(f, company, persons=[], on_progress)
            for f in self.phase1_facets
        ])

        # Extract discovered persons
        discovered = self._extract_persons(phase1_results)
        person_names = [p["name"] for p in discovered[:5]]

        await on_progress("discovery", f"found {len(person_names)} persons")

        # Phase 2: per-person deep dive
        phase2_facets = []
        for name in person_names:
            phase2_facets.extend([
                BackgroundFacet(),
                AcademicFacet(),
                PatentsFacet(),  # person-specific queries only
            ])

        phase2_results = await gather(*[
            safe_run(f, company, persons=[person_names[i // 3]], on_progress)
            for i, f in enumerate(phase2_facets)
        ])

        all_findings = merge(phase1_results + phase2_results)
        return all_findings

    def _extract_persons(self, results) -> list[dict]:
        """Pull KeyPersonExtraction findings, dedupe, sort, return top 5."""
        ...

    def assemble(self, company, findings) -> dict:
        """Build report dict with company profile, narratives, persons, etc."""
        ...
```

**Key behaviors:**
- Phase 1 and Phase 2 share the same crawl/extraction semaphores to respect API rate limits
- `safe_run` wraps each facet in try/except, same as existing Orchestrator
- Progress callbacks differentiate phases: `"[phase1] sec: searching"`, `"[phase2] background/Palmer Luckey: extracting"`

### 4. API Endpoint

**File:** `backend/app/routers/investigate.py` (modified)

New endpoint alongside existing:

```python
@router.post("/investigate/company", response_model=InvestigateResponse)
async def create_company_investigation(req: CompanyInvestigateRequest):
    investigation_id = str(uuid.uuid4())
    investigations[investigation_id] = {
        "id": investigation_id,
        "status": "pending",
        "company_name": req.company,
    }
    asyncio.create_task(
        run_company_investigation(investigation_id, req.company)
    )
    return InvestigateResponse(investigation_id=investigation_id, status="pending")
```

Uses existing `GET /investigate/{id}` and `GET /investigate/{id}/report` for polling and report retrieval.

### 5. Schema Additions

**File:** `backend/app/schemas/findings.py` (modified)

Add three new extraction models:

```python
class CompanyProfileExtraction(BaseModel):
    founded_year: int | None = None
    hq_location: str | None = None
    employee_count: int | None = None
    industry: str | None = None
    website: str | None = None
    confidence: float = 0.0

class CompanyNarrativeExtraction(BaseModel):
    history_summary: str | None = None
    mission_vision: str | None = None
    products_description: str | None = None
    confidence: float = 0.0

class KeyPersonExtraction(BaseModel):
    name: str
    title: str | None = None
    relevance_score: float = 0.5
    confidence: float = 0.0
```

**File:** `backend/app/schemas/investigation.py` (modified)

```python
class CompanyInvestigateRequest(BaseModel):
    company: str
```

### 6. Merger Additions

**File:** `backend/app/services/merger.py` (modified)

Add category-specific matchers for:

- `"company_profile"` — dedupe by field overlap (merge structured fields from multiple pages)
- `"company_narrative"` — dedupe by taking the longest/highest-confidence narrative per section
- `"key_person"` — dedupe by fuzzy name match, keep highest relevance_score

### 7. Report Template Updates

**File:** `backend/app/templates/report.html` (modified)

Add two new sections after the header, before the grid-2 company/SEC section:

**Company Profile card** — structured kv-table with founded year, HQ, industry, employee count, website. Same glass panel styling as existing sections.

**Company Narrative section** — three prose blocks (History, Mission & Vision, Products & Services) rendered as styled paragraphs inside a glass panel. Each block has a sub-label header. Empty blocks hidden.

### 8. Assembly Logic

`CompanyOrchestrator.assemble()` builds the same output shape as the existing `Orchestrator.assemble()` with additions:

```python
{
    "company_name": company,
    "company_profile": {            # NEW — structured fields
        "founded_year": ...,
        "hq_location": ...,
        ...
    },
    "company_narrative": {          # NEW — prose blocks
        "history_summary": "...",
        "mission_vision": "...",
        "products_description": "..."
    },
    "company": company_data,        # existing SEC/funding merged fields
    "persons": persons_data,        # existing person structure
    "discovered_persons": [...],    # NEW — list of {name, title} discovered
    "news": news_data,
    "findings": [...],
    "metadata": {
        "facets_completed": [...],
        "facets_empty": [...],
        "total_findings": N,
        "persons_discovered": 5,    # NEW
        "duration_seconds": T,
        "phase1_duration": T1,      # NEW
        "phase2_duration": T2,      # NEW
    }
}
```

## What stays unchanged

- All 6 existing facets (sec, background, academic, patents, funding, news)
- Existing `POST /investigate` endpoint and `Orchestrator`
- `SearchService`, `CrawlerService`, `ExtractorService`
- `FindingCreate` schema
- `FindingMerger` core logic (only new category matchers added)

## File summary

| File | Action |
|------|--------|
| `backend/app/facets/company_profile.py` | CREATE |
| `backend/app/facets/person_discovery.py` | CREATE |
| `backend/app/services/company_orchestrator.py` | CREATE |
| `backend/app/routers/investigate.py` | MODIFY — add `/investigate/company` endpoint |
| `backend/app/schemas/findings.py` | MODIFY — add 3 extraction models |
| `backend/app/schemas/investigation.py` | MODIFY — add `CompanyInvestigateRequest` |
| `backend/app/templates/report.html` | MODIFY — add profile + narrative sections |
| `backend/app/services/merger.py` | MODIFY — add 3 category matchers |
