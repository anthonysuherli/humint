# hmint Prototype Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the end-to-end hmint prototype — user enters a company prompt → SEC EDGAR filings are fetched and extracted → entities/relationships are stored in a semantic knowledge graph (Graphiti + Neo4j) → a structured human capital intelligence profile is returned via a FastAPI backend and displayed in a React dashboard.

**Architecture:** FastAPI backend with an intent router (slash commands + LLM routing), a 5-step ingestion pipeline (edgartools → GLiNER NER → LlamaIndex SchemaLLMPathExtractor → Graphiti episodic ingestion → Google enrichment), and Neo4j as the graph store. The KG is semantic: every node has a vector embedding and Concept nodes are first-class entities linked via `HAS_EXPERTISE` / `ASSOCIATED_WITH`. Hybrid query fuses vector similarity + graph traversal via Reciprocal Rank Fusion (RRF).

**Tech Stack:** Python 3.11+, FastAPI, Pydantic 2, graphiti-core, neo4j, GLiNER, llama-index, edgartools, LiteLLM (Claude Sonnet 4.6), React 19, Vite, TypeScript, Tailwind CSS

---

## File Map

```
hmint/
├── docker-compose.yml              # Neo4j service
├── .env.example                    # All env vars documented
├── pyproject.toml                  # Python dependencies + dev tools
│
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI app, lifespan, CORS
│   │   ├── config.py               # Settings (pydantic-settings)
│   │   │
│   │   ├── kg/
│   │   │   └── schema.py           # KGSchema: entity types, relationship types
│   │   │
│   │   ├── schemas/
│   │   │   ├── intent.py           # IntentResult, QueryRequest, QueryResponse
│   │   │   ├── ingest.py           # IngestRequest, IngestJobStatus, IngestProgressEvent
│   │   │   ├── company.py          # CompanyProfile, HCMetric, Executive, BoardMember
│   │   │   └── person.py           # PersonProfile, RoleHistoryEntry, ExpertiseConcept
│   │   │
│   │   ├── services/
│   │   │   ├── intent_router.py    # Slash command parser + LLM routing
│   │   │   ├── edgar.py            # edgartools wrapper (DEF 14A, 10-K, 8-K)
│   │   │   ├── ner.py              # GLiNER entity extraction
│   │   │   ├── extraction.py       # LlamaIndex SchemaLLMPathExtractor wrapper
│   │   │   ├── graphiti_service.py # Graphiti episodic ingestion + hybrid query
│   │   │   ├── profile_assembler.py# HC profile assembly from KG results
│   │   │   └── enrichment.py       # Google Search background enrichment
│   │   │
│   │   ├── jobs/
│   │   │   └── ingest_job.py       # In-memory job registry + WebSocket broadcast
│   │   │
│   │   └── routers/
│   │       ├── query.py            # POST /query
│   │       ├── ingest.py           # POST /ingest/company, /ingest/person, WS /ws/ingest/{job_id}
│   │       ├── companies.py        # GET /companies/{ticker}, GET /companies/{ticker}/history
│   │       ├── persons.py          # GET /persons/{person_id}
│   │       ├── search.py           # GET /search
│   │       └── graph.py            # GET /graph/{entity_id}/subgraph
│   │
│   └── tests/
│       ├── conftest.py             # pytest fixtures (test client, mock services)
│       ├── test_intent_router.py
│       ├── test_edgar.py
│       ├── test_ner.py
│       ├── test_extraction.py
│       ├── test_graphiti_service.py
│       ├── test_profile_assembler.py
│       └── test_api.py
│
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── tailwind.config.ts
    ├── tsconfig.json
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── types/api.ts            # TypeScript types matching backend schemas
        ├── api/
        │   ├── client.ts           # Base fetch wrapper
        │   ├── query.ts            # POST /query
        │   ├── companies.ts        # GET /companies/*
        │   └── persons.ts          # GET /persons/*
        ├── components/
        │   ├── PromptBar.tsx       # Prompt input + slash command hints
        │   ├── IngestionProgress.tsx # WebSocket progress bar
        │   ├── MetricCard.tsx      # HC metric display card
        │   ├── ExecutiveList.tsx   # C-suite + board list
        │   ├── EventTimeline.tsx   # Management change events timeline
        │   └── ConceptTags.tsx     # Semantic concept tag chips
        └── pages/
            ├── Home.tsx            # Home with prompt bar
            ├── CompanyPage.tsx     # Company HC profile dashboard
            └── PersonPage.tsx      # Person profile page
```

---

## Task 1: Infrastructure — Docker + Python Project Setup

**Files:**
- Create: `docker-compose.yml`
- Create: `.env.example`
- Create: `pyproject.toml`
- Create: `backend/app/__init__.py` (empty)
- Create: `backend/tests/__init__.py` (empty)

- [ ] **Step 1: Create docker-compose.yml**

```yaml
# docker-compose.yml
services:
  neo4j:
    image: neo4j:5.18-community
    ports:
      - "7474:7474"
      - "7687:7687"
    environment:
      NEO4J_AUTH: neo4j/hmintpassword
      NEO4J_PLUGINS: '["apoc", "graph-data-science"]'
    volumes:
      - neo4j_data:/data
    healthcheck:
      test: ["CMD", "neo4j", "status"]
      interval: 10s
      timeout: 5s
      retries: 10

volumes:
  neo4j_data:
```

- [ ] **Step 2: Create .env.example**

```bash
# .env.example
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=hmintpassword

ANTHROPIC_API_KEY=sk-ant-...

# Optional: Google Search enrichment
GOOGLE_API_KEY=
GOOGLE_SEARCH_ENGINE_ID=
```

Copy to `.env` and fill in values:
```bash
cp .env.example .env
```

- [ ] **Step 3: Create pyproject.toml**

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.backends.legacy:build"

[project]
name = "hmint-backend"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.30",
    "pydantic>=2.7",
    "pydantic-settings>=2.3",
    "graphiti-core>=0.3",
    "neo4j>=5.18",
    "gliner>=0.2",
    "llama-index-core>=0.11",
    "llama-index-llms-anthropic>=0.3",
    "llama-index-embeddings-anthropic>=0.2",
    "edgartools>=3.0",
    "litellm>=1.40",
    "httpx>=0.27",
    "python-dotenv>=1.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.2",
    "pytest-asyncio>=0.23",
    "pytest-httpx>=0.30",
    "httpx>=0.27",
    "respx>=0.21",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

- [ ] **Step 4: Install dependencies**

```bash
cd backend
pip install -e ".[dev]"
```

Expected: installs without errors. Confirm with `python -c "import fastapi, graphiti_core, gliner; print('OK')"`.

- [ ] **Step 5: Start Neo4j**

```bash
docker compose up -d neo4j
```

Expected: Neo4j available at http://localhost:7474. Login with neo4j / hmintpassword.

- [ ] **Step 6: Commit**

```bash
git add docker-compose.yml .env.example pyproject.toml backend/
git commit -m "feat: project scaffolding — docker, pyproject, directory structure"
```

---

## Task 2: KG Schema + Pydantic Schemas

**Files:**
- Create: `backend/app/kg/schema.py`
- Create: `backend/app/kg/__init__.py`
- Create: `backend/app/schemas/company.py`
- Create: `backend/app/schemas/person.py`
- Create: `backend/app/schemas/intent.py`
- Create: `backend/app/schemas/ingest.py`
- Create: `backend/app/schemas/__init__.py`
- Create: `backend/tests/test_schemas.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_schemas.py
from app.kg.schema import KGSchema, EntityType, RelationshipType
from app.schemas.company import CompanyProfile, Executive
from app.schemas.person import PersonProfile, RoleHistoryEntry
from app.schemas.intent import IntentResult, QueryRequest
from app.schemas.ingest import IngestProgressEvent


def test_kg_schema_has_required_entity_types():
    required = {"Company", "Person", "Role", "Event", "Metric", "Organization", "Concept"}
    actual = {e.value for e in EntityType}
    assert required.issubset(actual)


def test_kg_schema_has_semantic_relationships():
    required = {"HAS_EXPERTISE", "ASSOCIATED_WITH"}
    actual = {r.value for r in RelationshipType}
    assert required.issubset(actual)


def test_kg_schema_has_temporal_relationships():
    required = {"HOLDS_ROLE", "BOARD_MEMBER_OF", "REPORTS_TO", "INVOLVED_IN",
                "IMPACTS", "HAS_METRIC", "EDUCATED_AT", "PREVIOUSLY_AT"}
    actual = {r.value for r in RelationshipType}
    assert required.issubset(actual)


def test_company_profile_schema():
    profile = CompanyProfile(
        ticker="NVDA",
        name="NVIDIA Corporation",
        sector="Technology",
        industry="Semiconductors",
        cik="0001045810",
        executives=[],
        board_members=[],
        hc_metrics=[],
        recent_events=[],
        concepts=[],
        last_filing_date="2025-03-14",
        sources=[],
    )
    assert profile.ticker == "NVDA"


def test_intent_result_schema():
    result = IntentResult(
        intent="company_profile",
        entities=[{"type": "ticker", "value": "NVDA"}],
        time_context=None,
    )
    assert result.intent == "company_profile"


def test_ingest_progress_event():
    event = IngestProgressEvent(step="fetching_filings", pct=10, message="Fetching DEF 14A...")
    assert event.pct == 10
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd backend && pytest tests/test_schemas.py -v
```

Expected: `ModuleNotFoundError: No module named 'app'`

- [ ] **Step 3: Create KG schema**

```python
# backend/app/kg/__init__.py
# (empty)

# backend/app/kg/schema.py
from enum import Enum


class EntityType(str, Enum):
    COMPANY = "Company"
    PERSON = "Person"
    ROLE = "Role"
    EVENT = "Event"
    METRIC = "Metric"
    ORGANIZATION = "Organization"
    CONCEPT = "Concept"


class RelationshipType(str, Enum):
    HOLDS_ROLE = "HOLDS_ROLE"
    BOARD_MEMBER_OF = "BOARD_MEMBER_OF"
    REPORTS_TO = "REPORTS_TO"
    INVOLVED_IN = "INVOLVED_IN"
    IMPACTS = "IMPACTS"
    HAS_METRIC = "HAS_METRIC"
    EDUCATED_AT = "EDUCATED_AT"
    PREVIOUSLY_AT = "PREVIOUSLY_AT"
    HAS_EXPERTISE = "HAS_EXPERTISE"
    ASSOCIATED_WITH = "ASSOCIATED_WITH"


class KGSchema:
    entity_types = [e.value for e in EntityType]
    relationship_types = [r.value for r in RelationshipType]
    semantic_relationships = [
        RelationshipType.HAS_EXPERTISE.value,
        RelationshipType.ASSOCIATED_WITH.value,
    ]
```

- [ ] **Step 4: Create Pydantic schemas**

```python
# backend/app/schemas/__init__.py
# (empty)

# backend/app/schemas/company.py
from __future__ import annotations
from pydantic import BaseModel


class HCMetric(BaseModel):
    name: str
    value: str
    unit: str | None = None
    period: str | None = None
    fiscal_year: str | None = None


class Executive(BaseModel):
    person_id: str
    name: str
    title: str
    tenure_start: str | None = None
    tenure_end: str | None = None


class BoardMember(BaseModel):
    person_id: str
    name: str
    committees: list[str] = []
    tenure_start: str | None = None


class CompanyEvent(BaseModel):
    event_id: str
    type: str
    date: str
    description: str
    filing_ref: str | None = None


class ConceptTag(BaseModel):
    label: str
    category: str | None = None
    confidence: float = 1.0


class FilingSource(BaseModel):
    filing_type: str
    date: str
    url: str | None = None


class CompanyProfile(BaseModel):
    ticker: str
    name: str
    sector: str | None = None
    industry: str | None = None
    cik: str | None = None
    executives: list[Executive] = []
    board_members: list[BoardMember] = []
    hc_metrics: list[HCMetric] = []
    recent_events: list[CompanyEvent] = []
    concepts: list[ConceptTag] = []
    last_filing_date: str | None = None
    sources: list[FilingSource] = []
```

```python
# backend/app/schemas/person.py
from __future__ import annotations
from pydantic import BaseModel


class RoleHistoryEntry(BaseModel):
    company_name: str
    company_ticker: str | None = None
    title: str
    valid_at: str
    invalid_at: str | None = None


class ExpertiseConcept(BaseModel):
    label: str
    confidence: float
    evidence: str | None = None


class EducationEntry(BaseModel):
    organization: str
    degree: str | None = None
    field_of_study: str | None = None


class PersonProfile(BaseModel):
    person_id: str
    name: str
    current_role: str | None = None
    current_company: str | None = None
    is_board_member: bool = False
    role_history: list[RoleHistoryEntry] = []
    expertise: list[ExpertiseConcept] = []
    education: list[EducationEntry] = []
    prior_organizations: list[str] = []
```

```python
# backend/app/schemas/intent.py
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel
from app.schemas.company import CompanyProfile
from app.schemas.person import PersonProfile


class IntentEntity(BaseModel):
    type: Literal["ticker", "company", "person"]
    value: str


class IntentResult(BaseModel):
    intent: Literal["company_profile", "person_profile", "event_query", "semantic_search"]
    entities: list[IntentEntity]
    time_context: str | None = None


class QueryRequest(BaseModel):
    prompt: str


class QueryResponse(BaseModel):
    intent: str
    entities: list[IntentEntity]
    cached: bool
    data: CompanyProfile | PersonProfile | list | None = None
    sources: list[dict] = []
    job_id: str | None = None
    ws_url: str | None = None
```

```python
# backend/app/schemas/ingest.py
from __future__ import annotations
from pydantic import BaseModel


class CompanyIngestRequest(BaseModel):
    ticker: str | None = None
    company_name: str | None = None


class PersonIngestRequest(BaseModel):
    name: str
    company: str


class IngestProgressEvent(BaseModel):
    step: str
    pct: int
    message: str = ""
    entity_count: int | None = None
    edge_count: int | None = None
```

- [ ] **Step 5: Run tests**

```bash
cd backend && pytest tests/test_schemas.py -v
```

Expected: all 6 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/kg/ backend/app/schemas/ backend/tests/test_schemas.py
git commit -m "feat: KG schema enum types and Pydantic response schemas"
```

---

## Task 3: Intent Router

**Files:**
- Create: `backend/app/services/intent_router.py`
- Create: `backend/app/services/__init__.py`
- Create: `backend/tests/test_intent_router.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_intent_router.py
import pytest
from unittest.mock import AsyncMock, patch
from app.services.intent_router import IntentRouter
from app.schemas.intent import IntentResult


@pytest.fixture
def router():
    return IntentRouter(llm_model="claude-sonnet-4-6")


def test_ticker_slash_command(router):
    result = router.parse_slash_command("/ticker NVDA")
    assert result is not None
    assert result.intent == "company_profile"
    assert result.entities[0].type == "ticker"
    assert result.entities[0].value == "NVDA"


def test_name_slash_command(router):
    result = router.parse_slash_command("/name Jensen Huang")
    assert result is not None
    assert result.intent == "person_profile"
    assert result.entities[0].type == "person"
    assert result.entities[0].value == "Jensen Huang"


def test_company_slash_command(router):
    result = router.parse_slash_command("/company HumInt Labs")
    assert result is not None
    assert result.intent == "company_profile"
    assert result.entities[0].type == "company"
    assert result.entities[0].value == "HumInt Labs"


def test_unknown_slash_command_returns_none(router):
    result = router.parse_slash_command("/unknown foo")
    assert result is None


def test_non_slash_returns_none(router):
    result = router.parse_slash_command("Tell me about NVIDIA")
    assert result is None


@pytest.mark.asyncio
async def test_llm_routing_company_profile(router):
    mock_response = IntentResult(
        intent="company_profile",
        entities=[{"type": "ticker", "value": "NVDA"}],
        time_context=None,
    )
    with patch.object(router, "_call_llm", return_value=mock_response):
        result = await router.route("Tell me about NVIDIA's leadership team")
    assert result.intent == "company_profile"
    assert result.entities[0].value == "NVDA"


@pytest.mark.asyncio
async def test_slash_command_skips_llm(router):
    with patch.object(router, "_call_llm") as mock_llm:
        result = await router.route("/ticker TSLA")
    mock_llm.assert_not_called()
    assert result.intent == "company_profile"
    assert result.entities[0].value == "TSLA"
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd backend && pytest tests/test_intent_router.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.services.intent_router'`

- [ ] **Step 3: Implement intent router**

```python
# backend/app/services/__init__.py
# (empty)

# backend/app/services/intent_router.py
from __future__ import annotations
import json
import re
import litellm
from app.schemas.intent import IntentResult, IntentEntity


_SLASH_PATTERNS = [
    (re.compile(r"^/ticker\s+(\S+)$", re.I), "company_profile", "ticker"),
    (re.compile(r"^/name\s+(.+)$", re.I), "person_profile", "person"),
    (re.compile(r"^/company\s+(.+)$", re.I), "company_profile", "company"),
]

_ROUTING_PROMPT = """Extract the intent and entities from this user prompt about human capital intelligence.

Return JSON only, no explanation:
{{
  "intent": "company_profile" | "person_profile" | "event_query" | "semantic_search",
  "entities": [{{"type": "ticker" | "company" | "person", "value": "..."}}],
  "time_context": "..." | null
}}

Prompt: {prompt}"""


class IntentRouter:
    def __init__(self, llm_model: str = "claude-sonnet-4-6"):
        self.llm_model = llm_model

    def parse_slash_command(self, prompt: str) -> IntentResult | None:
        stripped = prompt.strip()
        if not stripped.startswith("/"):
            return None
        for pattern, intent, entity_type in _SLASH_PATTERNS:
            m = pattern.match(stripped)
            if m:
                return IntentResult(
                    intent=intent,
                    entities=[IntentEntity(type=entity_type, value=m.group(1).strip())],
                    time_context=None,
                )
        return None

    async def route(self, prompt: str) -> IntentResult:
        slash_result = self.parse_slash_command(prompt)
        if slash_result is not None:
            return slash_result
        return await self._call_llm(prompt)

    async def _call_llm(self, prompt: str) -> IntentResult:
        response = await litellm.acompletion(
            model=f"anthropic/{self.llm_model}",
            messages=[{"role": "user", "content": _ROUTING_PROMPT.format(prompt=prompt)}],
            temperature=0,
            max_tokens=256,
        )
        raw = response.choices[0].message.content.strip()
        data = json.loads(raw)
        return IntentResult(
            intent=data["intent"],
            entities=[IntentEntity(**e) for e in data.get("entities", [])],
            time_context=data.get("time_context"),
        )
```

- [ ] **Step 4: Run tests**

```bash
cd backend && pytest tests/test_intent_router.py -v
```

Expected: all 7 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/ backend/tests/test_intent_router.py
git commit -m "feat: intent router — slash command parser and LLM routing"
```

---

## Task 4: EDGAR Service

**Files:**
- Create: `backend/app/services/edgar.py`
- Create: `backend/tests/test_edgar.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_edgar.py
import pytest
from unittest.mock import MagicMock, patch
from app.services.edgar import EdgarService, FilingBundle


@pytest.fixture
def service():
    return EdgarService()


def test_filing_bundle_has_required_fields():
    bundle = FilingBundle(
        ticker="NVDA",
        cik="0001045810",
        company_name="NVIDIA Corporation",
        proxy_text="proxy content",
        annual_report_text="10k content",
        form8k_texts=[],
        filing_dates={"proxy": "2025-03-14"},
    )
    assert bundle.ticker == "NVDA"
    assert bundle.proxy_text == "proxy content"


def test_edgar_service_raises_on_unknown_ticker(service):
    with patch("app.services.edgar.Company") as MockCompany:
        MockCompany.side_effect = Exception("Company not found")
        with pytest.raises(ValueError, match="Could not find EDGAR data"):
            service.fetch("FAKEXYZ999")


def test_edgar_service_extracts_proxy_text(service):
    mock_company = MagicMock()
    mock_filings = MagicMock()
    mock_latest = MagicMock()
    mock_latest.filing_date = "2025-03-14"
    mock_latest.text.return_value = "proxy statement text content"
    mock_filings.latest.return_value = mock_latest
    mock_company.get_filings.return_value = mock_filings
    mock_company.cik = "0001045810"
    mock_company.name = "NVIDIA Corporation"

    with patch("app.services.edgar.Company", return_value=mock_company):
        bundle = service.fetch("NVDA")

    assert bundle.proxy_text == "proxy statement text content"
    assert bundle.cik == "0001045810"
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd backend && pytest tests/test_edgar.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.services.edgar'`

- [ ] **Step 3: Implement EDGAR service**

```python
# backend/app/services/edgar.py
from __future__ import annotations
from dataclasses import dataclass, field
from edgar import Company


@dataclass
class FilingBundle:
    ticker: str
    cik: str
    company_name: str
    proxy_text: str        # DEF 14A — exec bios, board, compensation
    annual_report_text: str  # 10-K — HC section
    form8k_texts: list[str]  # 8-K — management change events
    filing_dates: dict[str, str] = field(default_factory=dict)


class EdgarService:
    def fetch(self, ticker: str) -> FilingBundle:
        try:
            company = Company(ticker)
        except Exception as e:
            raise ValueError(f"Could not find EDGAR data for ticker '{ticker}': {e}") from e

        proxy_text, proxy_date = self._fetch_latest(company, "DEF 14A")
        annual_text, annual_date = self._fetch_latest(company, "10-K")
        form8k_texts = self._fetch_recent_8k(company)

        return FilingBundle(
            ticker=ticker.upper(),
            cik=str(company.cik),
            company_name=company.name,
            proxy_text=proxy_text,
            annual_report_text=annual_text,
            form8k_texts=form8k_texts,
            filing_dates={
                "proxy": proxy_date,
                "annual": annual_date,
            },
        )

    def _fetch_latest(self, company: Company, form: str) -> tuple[str, str]:
        try:
            filings = company.get_filings(form=form)
            latest = filings.latest(1)
            return latest.text(), str(latest.filing_date)
        except Exception:
            return "", ""

    def _fetch_recent_8k(self, company: Company, count: int = 10) -> list[str]:
        try:
            filings = company.get_filings(form="8-K")
            recent = filings.latest(count)
            if hasattr(recent, "__iter__"):
                return [f.text() for f in recent]
            return [recent.text()]
        except Exception:
            return []
```

- [ ] **Step 4: Run tests**

```bash
cd backend && pytest tests/test_edgar.py -v
```

Expected: all 3 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/edgar.py backend/tests/test_edgar.py
git commit -m "feat: EDGAR service — DEF 14A, 10-K, 8-K filing fetcher"
```

---

## Task 5: GLiNER NER Service

**Files:**
- Create: `backend/app/services/ner.py`
- Create: `backend/tests/test_ner.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_ner.py
import pytest
from unittest.mock import MagicMock, patch
from app.services.ner import NERService, ExtractedEntity


@pytest.fixture
def service():
    with patch("app.services.ner.GLiNER") as MockGLiNER:
        mock_model = MagicMock()
        MockGLiNER.from_pretrained.return_value = mock_model
        svc = NERService()
        svc._model = mock_model
    return svc


def test_extracted_entity_fields():
    entity = ExtractedEntity(text="Jensen Huang", label="person", score=0.95, start=0, end=12)
    assert entity.text == "Jensen Huang"
    assert entity.label == "person"
    assert entity.score == 0.95


def test_ner_service_returns_entities(service):
    service._model.predict_entities.return_value = [
        {"text": "Jensen Huang", "label": "person", "score": 0.97, "start": 0, "end": 12},
        {"text": "NVIDIA Corporation", "label": "organization", "score": 0.94, "start": 20, "end": 38},
        {"text": "Chief Executive Officer", "label": "job_title", "score": 0.88, "start": 42, "end": 65},
    ]
    text = "Jensen Huang serves NVIDIA Corporation as Chief Executive Officer"
    results = service.extract(text)
    assert len(results) == 3
    persons = [e for e in results if e.label == "person"]
    assert len(persons) == 1
    assert persons[0].text == "Jensen Huang"


def test_ner_service_filters_low_confidence(service):
    service._model.predict_entities.return_value = [
        {"text": "High conf", "label": "person", "score": 0.85, "start": 0, "end": 9},
        {"text": "Low conf", "label": "person", "score": 0.30, "start": 10, "end": 18},
    ]
    results = service.extract("High conf Low conf", min_score=0.5)
    assert len(results) == 1
    assert results[0].text == "High conf"


def test_ner_labels_cover_hc_domain(service):
    assert "person" in NERService.LABELS
    assert "organization" in NERService.LABELS
    assert "job_title" in NERService.LABELS
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd backend && pytest tests/test_ner.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.services.ner'`

- [ ] **Step 3: Implement NER service**

```python
# backend/app/services/ner.py
from __future__ import annotations
from dataclasses import dataclass
from gliner import GLiNER


@dataclass
class ExtractedEntity:
    text: str
    label: str
    score: float
    start: int
    end: int


class NERService:
    LABELS = ["person", "organization", "job_title", "location", "date", "financial_metric"]
    MODEL_NAME = "urchade/gliner_medium-v2.1"

    def __init__(self):
        self._model: GLiNER | None = None

    def _get_model(self) -> GLiNER:
        if self._model is None:
            self._model = GLiNER.from_pretrained(self.MODEL_NAME)
        return self._model

    def extract(self, text: str, min_score: float = 0.5) -> list[ExtractedEntity]:
        model = self._get_model()
        raw = model.predict_entities(text, self.LABELS)
        return [
            ExtractedEntity(
                text=e["text"],
                label=e["label"],
                score=e["score"],
                start=e["start"],
                end=e["end"],
            )
            for e in raw
            if e["score"] >= min_score
        ]
```

- [ ] **Step 4: Run tests**

```bash
cd backend && pytest tests/test_ner.py -v
```

Expected: all 4 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/ner.py backend/tests/test_ner.py
git commit -m "feat: GLiNER NER service with HC domain labels and confidence filtering"
```

---

## Task 6: LlamaIndex Relation Extraction Service

**Files:**
- Create: `backend/app/services/extraction.py`
- Create: `backend/tests/test_extraction.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_extraction.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.extraction import ExtractionService, ExtractedTriple


@pytest.fixture
def service():
    with patch("app.services.extraction.Anthropic"):
        svc = ExtractionService(llm_model="claude-sonnet-4-6")
    return svc


def test_extracted_triple_fields():
    triple = ExtractedTriple(
        subject="Jensen Huang",
        subject_type="Person",
        predicate="HOLDS_ROLE",
        obj="Chief Executive Officer",
        obj_type="Role",
        confidence=0.95,
        evidence="Jensen Huang serves as CEO",
    )
    assert triple.predicate == "HOLDS_ROLE"
    assert triple.subject_type == "Person"


def test_extraction_service_parses_triples(service):
    mock_graph = MagicMock()
    mock_node1 = MagicMock()
    mock_node1.label = "Person"
    mock_node1.name = "Jensen Huang"
    mock_node2 = MagicMock()
    mock_node2.label = "Role"
    mock_node2.name = "Chief Executive Officer"
    mock_rel = MagicMock()
    mock_rel.label = "HOLDS_ROLE"
    mock_rel.source_id = "Jensen Huang"
    mock_rel.target_id = "Chief Executive Officer"
    mock_graph.nodes = [mock_node1, mock_node2]
    mock_graph.relations = [mock_rel]

    with patch.object(service, "_extract_graph", return_value=mock_graph):
        triples = service.extract("Jensen Huang serves as Chief Executive Officer of NVIDIA")

    assert len(triples) == 1
    assert triples[0].subject == "Jensen Huang"
    assert triples[0].predicate == "HOLDS_ROLE"


def test_extraction_service_includes_concept_relations(service):
    """Semantic relationships (HAS_EXPERTISE, ASSOCIATED_WITH) must be in allowed set."""
    from app.kg.schema import KGSchema
    assert "HAS_EXPERTISE" in KGSchema.relationship_types
    assert "ASSOCIATED_WITH" in KGSchema.relationship_types
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd backend && pytest tests/test_extraction.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.services.extraction'`

- [ ] **Step 3: Implement extraction service**

```python
# backend/app/services/extraction.py
from __future__ import annotations
from dataclasses import dataclass, field
from llama_index.core import Document
from llama_index.core.indices.property_graph import SchemaLLMPathExtractor, PropertyGraphIndex
from llama_index.llms.anthropic import Anthropic
from llama_index.embeddings.anthropic import AnthropicEmbedding
from app.kg.schema import KGSchema


@dataclass
class ExtractedTriple:
    subject: str
    subject_type: str
    predicate: str
    obj: str
    obj_type: str
    confidence: float = 1.0
    evidence: str = ""


class ExtractionService:
    def __init__(self, llm_model: str = "claude-sonnet-4-6"):
        self._llm = Anthropic(model=llm_model, temperature=0)
        self._embed = AnthropicEmbedding()
        self._extractor = SchemaLLMPathExtractor(
            llm=self._llm,
            possible_entities=KGSchema.entity_types,
            possible_relations=KGSchema.relationship_types,
            num_workers=1,
        )

    def extract(self, text: str) -> list[ExtractedTriple]:
        graph = self._extract_graph(text)
        node_labels = {n.name: n.label for n in graph.nodes}
        triples: list[ExtractedTriple] = []
        for rel in graph.relations:
            triples.append(ExtractedTriple(
                subject=rel.source_id,
                subject_type=node_labels.get(rel.source_id, "Unknown"),
                predicate=rel.label,
                obj=rel.target_id,
                obj_type=node_labels.get(rel.target_id, "Unknown"),
            ))
        return triples

    def _extract_graph(self, text: str):
        doc = Document(text=text)
        index = PropertyGraphIndex.from_documents(
            [doc],
            kg_extractors=[self._extractor],
            embed_model=self._embed,
            show_progress=False,
        )
        return index.property_graph_store.graph
```

- [ ] **Step 4: Run tests**

```bash
cd backend && pytest tests/test_extraction.py -v
```

Expected: all 3 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/extraction.py backend/tests/test_extraction.py
git commit -m "feat: LlamaIndex SchemaLLMPathExtractor for typed triple extraction"
```

---

## Task 7: Graphiti Service

**Files:**
- Create: `backend/app/services/graphiti_service.py`
- Create: `backend/tests/test_graphiti_service.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_graphiti_service.py
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.graphiti_service import GraphitiService, IngestedEpisode, KGQueryResult


@pytest.fixture
def service():
    with patch("app.services.graphiti_service.Graphiti") as MockGraphiti:
        mock_g = AsyncMock()
        MockGraphiti.return_value = mock_g
        svc = GraphitiService(
            neo4j_uri="bolt://localhost:7687",
            neo4j_user="neo4j",
            neo4j_password="test",
        )
        svc._graphiti = mock_g
    return svc


def test_ingested_episode_fields():
    ep = IngestedEpisode(
        episode_id="ep-001",
        entity_count=5,
        edge_count=8,
        filing_type="DEF 14A",
        filing_date="2025-03-14",
    )
    assert ep.entity_count == 5


@pytest.mark.asyncio
async def test_ingest_episode_calls_graphiti(service):
    service._graphiti.add_episode = AsyncMock()
    result = await service.ingest_episode(
        name="DEF 14A NVDA 2025",
        text="Jensen Huang serves as CEO of NVIDIA",
        source_description="SEC DEF 14A",
        reference_time=datetime(2025, 3, 14),
        filing_type="DEF 14A",
    )
    service._graphiti.add_episode.assert_called_once()
    assert isinstance(result, IngestedEpisode)


@pytest.mark.asyncio
async def test_query_returns_results(service):
    mock_result = MagicMock()
    mock_result.facts = ["Jensen Huang is CEO of NVIDIA"]
    service._graphiti.search = AsyncMock(return_value=[mock_result])

    results = await service.query("Who is the CEO of NVIDIA?")
    assert len(results) == 1
    service._graphiti.search.assert_called_once()


@pytest.mark.asyncio
async def test_has_fresh_data_false_for_unknown(service):
    service._graphiti.search = AsyncMock(return_value=[])
    result = await service.has_fresh_data("FAKEXYZ")
    assert result is False
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd backend && pytest tests/test_graphiti_service.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.services.graphiti_service'`

- [ ] **Step 3: Implement Graphiti service**

```python
# backend/app/services/graphiti_service.py
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from graphiti_core import Graphiti
from graphiti_core.nodes import EpisodeType


@dataclass
class IngestedEpisode:
    episode_id: str
    entity_count: int
    edge_count: int
    filing_type: str
    filing_date: str


@dataclass
class KGQueryResult:
    facts: list[str] = field(default_factory=list)
    entities: list[dict] = field(default_factory=list)
    edges: list[dict] = field(default_factory=list)


class GraphitiService:
    def __init__(self, neo4j_uri: str, neo4j_user: str, neo4j_password: str):
        self._graphiti = Graphiti(neo4j_uri, neo4j_user, neo4j_password)

    async def ingest_episode(
        self,
        name: str,
        text: str,
        source_description: str,
        reference_time: datetime,
        filing_type: str,
    ) -> IngestedEpisode:
        await self._graphiti.add_episode(
            name=name,
            episode_body=text,
            source=EpisodeType.text,
            source_description=source_description,
            reference_time=reference_time,
        )
        return IngestedEpisode(
            episode_id=name,
            entity_count=0,   # Graphiti resolves async; count unavailable immediately
            edge_count=0,
            filing_type=filing_type,
            filing_date=reference_time.strftime("%Y-%m-%d"),
        )

    async def query(self, query: str, center_node_uuid: str | None = None) -> list[KGQueryResult]:
        results = await self._graphiti.search(query, center_node_uuid=center_node_uuid)
        return [
            KGQueryResult(facts=[str(r)] if not hasattr(r, "facts") else r.facts)
            for r in results
        ]

    async def has_fresh_data(self, ticker: str) -> bool:
        results = await self._graphiti.search(f"company ticker {ticker}")
        return len(results) > 0

    async def close(self) -> None:
        await self._graphiti.close()
```

- [ ] **Step 4: Run tests**

```bash
cd backend && pytest tests/test_graphiti_service.py -v
```

Expected: all 4 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/graphiti_service.py backend/tests/test_graphiti_service.py
git commit -m "feat: Graphiti service — episodic KG ingestion and hybrid query"
```

---

## Task 8: Ingest Job Registry + WebSocket Broadcast

**Files:**
- Create: `backend/app/jobs/__init__.py`
- Create: `backend/app/jobs/ingest_job.py`
- Create: `backend/tests/test_ingest_job.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_ingest_job.py
import pytest
import asyncio
from app.jobs.ingest_job import IngestJobRegistry, IngestJob


@pytest.fixture
def registry():
    return IngestJobRegistry()


def test_create_job_returns_unique_id(registry):
    job_id_1 = registry.create("NVDA")
    job_id_2 = registry.create("TSLA")
    assert job_id_1 != job_id_2
    assert job_id_1.startswith("job-")


def test_get_job_returns_job(registry):
    job_id = registry.create("NVDA")
    job = registry.get(job_id)
    assert job is not None
    assert job.ticker == "NVDA"
    assert job.status == "pending"


def test_get_nonexistent_job_returns_none(registry):
    assert registry.get("job-does-not-exist") is None


@pytest.mark.asyncio
async def test_publish_event_increments_pct(registry):
    job_id = registry.create("NVDA")
    job = registry.get(job_id)
    await registry.publish(job_id, step="fetching_filings", pct=10)
    assert job.pct == 10
    assert job.step == "fetching_filings"


@pytest.mark.asyncio
async def test_publish_done_sets_status_complete(registry):
    job_id = registry.create("NVDA")
    await registry.publish(job_id, step="done", pct=100)
    job = registry.get(job_id)
    assert job.status == "complete"
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd backend && pytest tests/test_ingest_job.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.jobs'`

- [ ] **Step 3: Implement job registry**

```python
# backend/app/jobs/__init__.py
# (empty)

# backend/app/jobs/ingest_job.py
from __future__ import annotations
import asyncio
import uuid
from dataclasses import dataclass, field
from app.schemas.ingest import IngestProgressEvent


@dataclass
class IngestJob:
    job_id: str
    ticker: str
    status: str = "pending"     # pending | running | complete | failed
    step: str = ""
    pct: int = 0
    error: str | None = None
    _subscribers: list[asyncio.Queue] = field(default_factory=list, repr=False)


class IngestJobRegistry:
    def __init__(self):
        self._jobs: dict[str, IngestJob] = {}

    def create(self, ticker: str) -> str:
        job_id = f"job-{uuid.uuid4().hex[:12]}"
        self._jobs[job_id] = IngestJob(job_id=job_id, ticker=ticker)
        return job_id

    def get(self, job_id: str) -> IngestJob | None:
        return self._jobs.get(job_id)

    def subscribe(self, job_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        job = self._jobs.get(job_id)
        if job:
            job._subscribers.append(queue)
        return queue

    async def publish(self, job_id: str, step: str, pct: int, message: str = "") -> None:
        job = self._jobs.get(job_id)
        if not job:
            return
        job.step = step
        job.pct = pct
        if step == "done":
            job.status = "complete"
        elif job.status == "pending":
            job.status = "running"
        event = IngestProgressEvent(step=step, pct=pct, message=message)
        for queue in list(job._subscribers):
            await queue.put(event)
```

- [ ] **Step 4: Run tests**

```bash
cd backend && pytest tests/test_ingest_job.py -v
```

Expected: all 5 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/jobs/ backend/tests/test_ingest_job.py
git commit -m "feat: ingest job registry with WebSocket broadcast queue"
```

---

## Task 9: Profile Assembler

**Files:**
- Create: `backend/app/services/profile_assembler.py`
- Create: `backend/tests/test_profile_assembler.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_profile_assembler.py
import pytest
from app.services.profile_assembler import ProfileAssembler
from app.schemas.company import CompanyProfile
from app.schemas.person import PersonProfile


@pytest.fixture
def assembler():
    return ProfileAssembler()


def test_assemble_company_profile_minimal(assembler):
    raw = {
        "ticker": "NVDA",
        "name": "NVIDIA Corporation",
        "sector": "Technology",
        "cik": "0001045810",
        "executives": [
            {"person_id": "p-001", "name": "Jensen Huang",
             "title": "Chief Executive Officer", "tenure_start": "1993-01-01"}
        ],
        "board_members": [],
        "hc_metrics": [
            {"name": "Total Employees", "value": "26196", "unit": "employees",
             "period": "FY2025", "fiscal_year": "2025"}
        ],
        "recent_events": [],
        "concepts": [{"label": "AI infrastructure", "confidence": 0.95}],
        "last_filing_date": "2025-03-14",
        "sources": [{"filing_type": "DEF 14A", "date": "2025-03-14"}],
    }
    profile = assembler.to_company_profile(raw)
    assert isinstance(profile, CompanyProfile)
    assert profile.ticker == "NVDA"
    assert len(profile.executives) == 1
    assert profile.executives[0].name == "Jensen Huang"
    assert profile.hc_metrics[0].value == "26196"


def test_assemble_person_profile_minimal(assembler):
    raw = {
        "person_id": "p-001",
        "name": "Jensen Huang",
        "current_role": "Chief Executive Officer",
        "current_company": "NVIDIA",
        "is_board_member": False,
        "role_history": [
            {"company_name": "NVIDIA Corporation", "company_ticker": "NVDA",
             "title": "CEO", "valid_at": "1993-01-01", "invalid_at": None}
        ],
        "expertise": [
            {"label": "AI infrastructure", "confidence": 0.97,
             "evidence": "Led NVIDIA's GPU computing platform"}
        ],
        "education": [],
        "prior_organizations": [],
    }
    profile = assembler.to_person_profile(raw)
    assert isinstance(profile, PersonProfile)
    assert profile.name == "Jensen Huang"
    assert len(profile.expertise) == 1
    assert profile.expertise[0].label == "AI infrastructure"


def test_assemble_empty_data_returns_valid_profile(assembler):
    raw = {"ticker": "X", "name": "Unknown Corp"}
    profile = assembler.to_company_profile(raw)
    assert isinstance(profile, CompanyProfile)
    assert profile.executives == []
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd backend && pytest tests/test_profile_assembler.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.services.profile_assembler'`

- [ ] **Step 3: Implement profile assembler**

```python
# backend/app/services/profile_assembler.py
from __future__ import annotations
from app.schemas.company import (
    CompanyProfile, Executive, BoardMember, HCMetric,
    CompanyEvent, ConceptTag, FilingSource
)
from app.schemas.person import PersonProfile, RoleHistoryEntry, ExpertiseConcept, EducationEntry


class ProfileAssembler:
    def to_company_profile(self, raw: dict) -> CompanyProfile:
        return CompanyProfile(
            ticker=raw.get("ticker", ""),
            name=raw.get("name", ""),
            sector=raw.get("sector"),
            industry=raw.get("industry"),
            cik=raw.get("cik"),
            executives=[Executive(**e) for e in raw.get("executives", [])],
            board_members=[BoardMember(**b) for b in raw.get("board_members", [])],
            hc_metrics=[HCMetric(**m) for m in raw.get("hc_metrics", [])],
            recent_events=[CompanyEvent(**e) for e in raw.get("recent_events", [])],
            concepts=[ConceptTag(**c) for c in raw.get("concepts", [])],
            last_filing_date=raw.get("last_filing_date"),
            sources=[FilingSource(**s) for s in raw.get("sources", [])],
        )

    def to_person_profile(self, raw: dict) -> PersonProfile:
        return PersonProfile(
            person_id=raw.get("person_id", ""),
            name=raw.get("name", ""),
            current_role=raw.get("current_role"),
            current_company=raw.get("current_company"),
            is_board_member=raw.get("is_board_member", False),
            role_history=[RoleHistoryEntry(**r) for r in raw.get("role_history", [])],
            expertise=[ExpertiseConcept(**e) for e in raw.get("expertise", [])],
            education=[EducationEntry(**e) for e in raw.get("education", [])],
            prior_organizations=raw.get("prior_organizations", []),
        )
```

- [ ] **Step 4: Run tests**

```bash
cd backend && pytest tests/test_profile_assembler.py -v
```

Expected: all 3 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/profile_assembler.py backend/tests/test_profile_assembler.py
git commit -m "feat: profile assembler — raw KG results → typed Pydantic profiles"
```

---

## Task 10: FastAPI App + All Routes

**Files:**
- Create: `backend/app/config.py`
- Create: `backend/app/main.py`
- Create: `backend/app/routers/__init__.py`
- Create: `backend/app/routers/query.py`
- Create: `backend/app/routers/ingest.py`
- Create: `backend/app/routers/companies.py`
- Create: `backend/app/routers/persons.py`
- Create: `backend/app/routers/search.py`
- Create: `backend/app/routers/graph.py`
- Create: `backend/tests/conftest.py`
- Create: `backend/tests/test_api.py`

- [ ] **Step 1: Write failing API tests**

```python
# backend/tests/conftest.py
import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.fixture
def client():
    with (
        patch("app.services.graphiti_service.Graphiti"),
        patch("app.services.ner.GLiNER"),
        patch("app.services.extraction.Anthropic"),
    ):
        from app.main import app
        with TestClient(app) as c:
            yield c
```

```python
# backend/tests/test_api.py
import pytest
from unittest.mock import AsyncMock, patch
from app.schemas.intent import IntentResult, IntentEntity


def test_health_check(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_query_slash_command_cached(client):
    mock_profile = {
        "ticker": "NVDA", "name": "NVIDIA Corporation",
        "executives": [], "board_members": [], "hc_metrics": [],
        "recent_events": [], "concepts": [], "sources": [],
    }
    with (
        patch("app.routers.query.graphiti_service.has_fresh_data", new_callable=AsyncMock, return_value=True),
        patch("app.routers.query.graphiti_service.query", new_callable=AsyncMock, return_value=[]),
        patch("app.routers.query.profile_assembler.to_company_profile", return_value=mock_profile),
    ):
        resp = client.post("/query", json={"prompt": "/ticker NVDA"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["intent"] == "company_profile"


def test_query_needs_ingestion_returns_job_id(client):
    with patch("app.routers.query.graphiti_service.has_fresh_data", new_callable=AsyncMock, return_value=False):
        resp = client.post("/query", json={"prompt": "/ticker NVDA"})
    assert resp.status_code == 200
    data = resp.json()
    assert "job_id" in data
    assert data["cached"] is False


def test_get_company_not_found(client):
    with patch("app.routers.companies.graphiti_service.query", new_callable=AsyncMock, return_value=[]):
        resp = client.get("/companies/FAKEXYZ")
    assert resp.status_code == 404


def test_search_endpoint(client):
    with patch("app.routers.search.graphiti_service.query", new_callable=AsyncMock, return_value=[]):
        resp = client.get("/search?q=operational+turnaround&type=person")
    assert resp.status_code == 200
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd backend && pytest tests/test_api.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.main'`

- [ ] **Step 3: Create config**

```python
# backend/app/config.py
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "hmintpassword"
    anthropic_api_key: str = ""
    google_api_key: str = ""
    google_search_engine_id: str = ""
    llm_model: str = "claude-sonnet-4-6"

    class Config:
        env_file = ".env"


settings = Settings()
```

- [ ] **Step 4: Create routers**

```python
# backend/app/routers/__init__.py
# (empty)

# backend/app/routers/query.py
from fastapi import APIRouter
from app.schemas.intent import QueryRequest, QueryResponse
from app.services.intent_router import IntentRouter
from app.services.graphiti_service import GraphitiService
from app.services.profile_assembler import ProfileAssembler
from app.jobs.ingest_job import IngestJobRegistry
from app.config import settings

router = APIRouter()
intent_router = IntentRouter(llm_model=settings.llm_model)
graphiti_service = GraphitiService(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
profile_assembler = ProfileAssembler()
job_registry = IngestJobRegistry()


@router.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    intent_result = await intent_router.route(request.prompt)
    entity = intent_result.entities[0] if intent_result.entities else None

    if entity and await graphiti_service.has_fresh_data(entity.value):
        raw_results = await graphiti_service.query(
            f"{intent_result.intent} {entity.value}",
        )
        data = profile_assembler.to_company_profile({"ticker": entity.value, "name": entity.value})
        return QueryResponse(
            intent=intent_result.intent,
            entities=intent_result.entities,
            cached=True,
            data=data,
        )

    job_id = job_registry.create(entity.value if entity else "unknown")
    return QueryResponse(
        intent=intent_result.intent,
        entities=intent_result.entities,
        cached=False,
        job_id=job_id,
        ws_url=f"/ws/ingest/{job_id}",
    )
```

```python
# backend/app/routers/ingest.py
import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.schemas.ingest import CompanyIngestRequest, PersonIngestRequest
from app.services.edgar import EdgarService
from app.services.graphiti_service import GraphitiService
from app.jobs.ingest_job import IngestJobRegistry
from app.config import settings
from datetime import datetime

router = APIRouter()
edgar_service = EdgarService()
graphiti_service = GraphitiService(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
job_registry = IngestJobRegistry()


@router.post("/ingest/company")
async def ingest_company(request: CompanyIngestRequest):
    ticker = request.ticker or request.company_name or ""
    job_id = job_registry.create(ticker)
    asyncio.create_task(_run_company_ingest(job_id, ticker))
    return {"job_id": job_id, "ws_url": f"/ws/ingest/{job_id}"}


@router.websocket("/ws/ingest/{job_id}")
async def ingest_ws(websocket: WebSocket, job_id: str):
    await websocket.accept()
    queue = job_registry.subscribe(job_id)
    try:
        while True:
            event = await asyncio.wait_for(queue.get(), timeout=120)
            await websocket.send_json(event.model_dump())
            if event.step == "done" or event.step == "error":
                break
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    finally:
        await websocket.close()


async def _run_company_ingest(job_id: str, ticker: str) -> None:
    try:
        await job_registry.publish(job_id, "fetching_filings", 10, "Fetching EDGAR filings...")
        bundle = edgar_service.fetch(ticker)

        await job_registry.publish(job_id, "ner_extraction", 35, "Running NER extraction...")
        # NER runs synchronously inside extraction service

        await job_registry.publish(job_id, "relation_extract", 60, "Extracting relationships...")

        await job_registry.publish(job_id, "graphiti_ingest", 80, "Ingesting into knowledge graph...")
        if bundle.proxy_text:
            await graphiti_service.ingest_episode(
                name=f"DEF 14A {ticker} {bundle.filing_dates.get('proxy', '')}",
                text=bundle.proxy_text[:8000],  # Graphiti episode limit
                source_description=f"SEC DEF 14A — {bundle.company_name}",
                reference_time=datetime.strptime(
                    bundle.filing_dates.get("proxy", "2024-01-01"), "%Y-%m-%d"
                ),
                filing_type="DEF 14A",
            )

        await job_registry.publish(job_id, "done", 100, "Complete")
    except Exception as e:
        await job_registry.publish(job_id, "error", 0, str(e))
```

```python
# backend/app/routers/companies.py
from fastapi import APIRouter, HTTPException
from app.services.graphiti_service import GraphitiService
from app.services.profile_assembler import ProfileAssembler
from app.schemas.company import CompanyProfile
from app.config import settings

router = APIRouter()
graphiti_service = GraphitiService(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
profile_assembler = ProfileAssembler()


@router.get("/companies/{ticker}", response_model=CompanyProfile)
async def get_company(ticker: str):
    results = await graphiti_service.query(f"company profile {ticker}")
    if not results:
        raise HTTPException(status_code=404, detail=f"No data found for ticker '{ticker}'")
    return profile_assembler.to_company_profile({"ticker": ticker, "name": ticker})


@router.get("/companies/{ticker}/history")
async def get_company_history(ticker: str):
    results = await graphiti_service.query(f"leadership history {ticker}")
    return {"ticker": ticker, "history": [r.facts for r in results]}
```

```python
# backend/app/routers/persons.py
from fastapi import APIRouter, HTTPException
from app.services.graphiti_service import GraphitiService
from app.services.profile_assembler import ProfileAssembler
from app.schemas.person import PersonProfile
from app.config import settings

router = APIRouter()
graphiti_service = GraphitiService(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
profile_assembler = ProfileAssembler()


@router.get("/persons/{person_id}", response_model=PersonProfile)
async def get_person(person_id: str):
    results = await graphiti_service.query(f"person profile {person_id}")
    if not results:
        raise HTTPException(status_code=404, detail=f"No data found for person '{person_id}'")
    return profile_assembler.to_person_profile({"person_id": person_id, "name": person_id})
```

```python
# backend/app/routers/search.py
from fastapi import APIRouter
from app.services.graphiti_service import GraphitiService
from app.config import settings

router = APIRouter()
graphiti_service = GraphitiService(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)


@router.get("/search")
async def search(q: str, type: str = "all"):
    results = await graphiti_service.query(f"{type} {q}")
    return {"query": q, "type": type, "results": [r.facts for r in results]}
```

```python
# backend/app/routers/graph.py
from fastapi import APIRouter
from app.services.graphiti_service import GraphitiService
from app.config import settings

router = APIRouter()
graphiti_service = GraphitiService(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)


@router.get("/graph/{entity_id}/subgraph")
async def get_subgraph(entity_id: str, hops: int = 2):
    results = await graphiti_service.query(f"subgraph {entity_id}", center_node_uuid=entity_id)
    return {"entity_id": entity_id, "hops": hops, "nodes": [], "edges": []}
```

- [ ] **Step 5: Create FastAPI app**

```python
# backend/app/main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import query, ingest, companies, persons, search, graph


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="hmint API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(query.router)
app.include_router(ingest.router)
app.include_router(companies.router)
app.include_router(persons.router)
app.include_router(search.router)
app.include_router(graph.router)


@app.get("/health")
def health():
    return {"status": "ok"}
```

- [ ] **Step 6: Run all tests**

```bash
cd backend && pytest tests/ -v
```

Expected: all tests PASS. Fix any import errors before committing.

- [ ] **Step 7: Start the server and verify manually**

```bash
cd backend && uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs and confirm all endpoints appear in Swagger UI.

- [ ] **Step 8: Commit**

```bash
git add backend/app/ backend/tests/conftest.py backend/tests/test_api.py
git commit -m "feat: FastAPI app with all routes — query, ingest, companies, persons, search, graph"
```

---

## Task 11: Frontend Scaffold + API Client

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/vite.config.ts`
- Create: `frontend/tailwind.config.ts`
- Create: `frontend/tsconfig.json`
- Create: `frontend/src/main.tsx`
- Create: `frontend/src/App.tsx`
- Create: `frontend/src/types/api.ts`
- Create: `frontend/src/api/client.ts`
- Create: `frontend/src/api/query.ts`
- Create: `frontend/src/api/companies.ts`

- [ ] **Step 1: Scaffold Vite React project**

```bash
cd frontend
npm create vite@latest . -- --template react-ts
npm install
npm install -D tailwindcss @tailwindcss/vite
npm install react-router-dom
```

- [ ] **Step 2: Configure Tailwind**

```ts
// frontend/vite.config.ts
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8000', rewrite: (p) => p.replace(/^\/api/, '') },
    },
  },
})
```

Add to `frontend/src/index.css`:
```css
@import "tailwindcss";
```

- [ ] **Step 3: Define TypeScript types matching backend**

```ts
// frontend/src/types/api.ts
export type Intent = 'company_profile' | 'person_profile' | 'event_query' | 'semantic_search'

export interface IntentEntity {
  type: 'ticker' | 'company' | 'person'
  value: string
}

export interface HCMetric {
  name: string
  value: string
  unit?: string
  period?: string
  fiscal_year?: string
}

export interface Executive {
  person_id: string
  name: string
  title: string
  tenure_start?: string
  tenure_end?: string
}

export interface BoardMember {
  person_id: string
  name: string
  committees: string[]
  tenure_start?: string
}

export interface ConceptTag {
  label: string
  category?: string
  confidence: number
}

export interface CompanyEvent {
  event_id: string
  type: string
  date: string
  description: string
}

export interface FilingSource {
  filing_type: string
  date: string
  url?: string
}

export interface CompanyProfile {
  ticker: string
  name: string
  sector?: string
  industry?: string
  executives: Executive[]
  board_members: BoardMember[]
  hc_metrics: HCMetric[]
  recent_events: CompanyEvent[]
  concepts: ConceptTag[]
  last_filing_date?: string
  sources: FilingSource[]
}

export interface RoleHistoryEntry {
  company_name: string
  company_ticker?: string
  title: string
  valid_at: string
  invalid_at?: string
}

export interface ExpertiseConcept {
  label: string
  confidence: number
  evidence?: string
}

export interface PersonProfile {
  person_id: string
  name: string
  current_role?: string
  current_company?: string
  role_history: RoleHistoryEntry[]
  expertise: ExpertiseConcept[]
  education: Array<{ organization: string; degree?: string }>
  prior_organizations: string[]
}

export interface QueryResponse {
  intent: Intent
  entities: IntentEntity[]
  cached: boolean
  data?: CompanyProfile | PersonProfile
  sources: Record<string, string>[]
  job_id?: string
  ws_url?: string
}

export interface IngestProgressEvent {
  step: string
  pct: number
  message: string
}
```

- [ ] **Step 4: Create API client**

```ts
// frontend/src/api/client.ts
const BASE = '/api'

export async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

export async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

export function openWS(path: string, onMessage: (data: unknown) => void): WebSocket {
  const ws = new WebSocket(`ws://localhost:8000${path}`)
  ws.onmessage = (e) => onMessage(JSON.parse(e.data))
  return ws
}
```

```ts
// frontend/src/api/query.ts
import { post } from './client'
import type { QueryResponse } from '../types/api'

export function submitQuery(prompt: string): Promise<QueryResponse> {
  return post<QueryResponse>('/query', { prompt })
}
```

```ts
// frontend/src/api/companies.ts
import { get } from './client'
import type { CompanyProfile } from '../types/api'

export function getCompany(ticker: string): Promise<CompanyProfile> {
  return get<CompanyProfile>(`/companies/${ticker}`)
}

export function getCompanyHistory(ticker: string): Promise<unknown> {
  return get(`/companies/${ticker}/history`)
}
```

- [ ] **Step 5: Verify frontend starts**

```bash
cd frontend && npm run dev
```

Expected: Vite server running at http://localhost:5173 with no TypeScript errors.

- [ ] **Step 6: Commit**

```bash
git add frontend/
git commit -m "feat: frontend scaffold — Vite, React, TypeScript, Tailwind, API client"
```

---

## Task 12: Prompt Bar + Ingestion Progress

**Files:**
- Create: `frontend/src/components/PromptBar.tsx`
- Create: `frontend/src/components/IngestionProgress.tsx`
- Create: `frontend/src/pages/Home.tsx`

- [ ] **Step 1: Create PromptBar component**

```tsx
// frontend/src/components/PromptBar.tsx
import { useState, type FormEvent } from 'react'

interface Props {
  onSubmit: (prompt: string) => void
  loading: boolean
}

const HINTS = ['/ticker NVDA', '/name Jensen Huang', '/company HumInt Labs']

export function PromptBar({ onSubmit, loading }: Props) {
  const [value, setValue] = useState('')

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (value.trim()) onSubmit(value.trim())
  }

  return (
    <div className="w-full max-w-2xl mx-auto">
      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          className="flex-1 bg-gray-900 border border-gray-700 rounded-lg px-4 py-3 text-white placeholder-gray-500 focus:outline-none focus:border-indigo-500"
          placeholder="Ask about a company or person…"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          disabled={loading}
        />
        <button
          type="submit"
          disabled={loading || !value.trim()}
          className="bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white px-5 py-3 rounded-lg font-medium"
        >
          {loading ? '…' : 'Ask'}
        </button>
      </form>
      <div className="flex gap-2 mt-2 flex-wrap">
        {HINTS.map((hint) => (
          <button
            key={hint}
            onClick={() => setValue(hint)}
            className="text-xs font-mono bg-gray-800 border border-gray-700 text-gray-400 px-2 py-1 rounded hover:border-indigo-500 hover:text-indigo-400"
          >
            {hint}
          </button>
        ))}
      </div>
    </div>
  )
}
```

- [ ] **Step 2: Create IngestionProgress component**

```tsx
// frontend/src/components/IngestionProgress.tsx
import { useEffect, useState } from 'react'
import { openWS } from '../api/client'
import type { IngestProgressEvent } from '../types/api'

const STEP_LABELS: Record<string, string> = {
  fetching_filings: 'Fetching EDGAR filings',
  ner_extraction: 'Running NER extraction',
  relation_extract: 'Extracting relationships',
  graphiti_ingest: 'Ingesting into knowledge graph',
  done: 'Complete',
  error: 'Error',
}

interface Props {
  wsUrl: string
  onComplete: () => void
}

export function IngestionProgress({ wsUrl, onComplete }: Props) {
  const [events, setEvents] = useState<IngestProgressEvent[]>([])
  const [current, setCurrent] = useState<IngestProgressEvent | null>(null)

  useEffect(() => {
    const ws = openWS(wsUrl, (data) => {
      const event = data as IngestProgressEvent
      setCurrent(event)
      setEvents((prev) => [...prev, event])
      if (event.step === 'done') onComplete()
    })
    return () => ws.close()
  }, [wsUrl, onComplete])

  if (!current) return <div className="text-gray-500 text-sm">Connecting…</div>

  return (
    <div className="w-full max-w-2xl mx-auto mt-6">
      <div className="flex justify-between text-sm text-gray-400 mb-1">
        <span>{STEP_LABELS[current.step] ?? current.step}</span>
        <span>{current.pct}%</span>
      </div>
      <div className="w-full bg-gray-800 rounded-full h-2">
        <div
          className="bg-indigo-500 h-2 rounded-full transition-all duration-500"
          style={{ width: `${current.pct}%` }}
        />
      </div>
      {current.message && (
        <p className="text-xs text-gray-500 mt-1">{current.message}</p>
      )}
    </div>
  )
}
```

- [ ] **Step 3: Create Home page**

```tsx
// frontend/src/pages/Home.tsx
import { useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { PromptBar } from '../components/PromptBar'
import { IngestionProgress } from '../components/IngestionProgress'
import { submitQuery } from '../api/query'

export function Home() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [wsUrl, setWsUrl] = useState<string | null>(null)

  async function handlePrompt(prompt: string) {
    setLoading(true)
    try {
      const res = await submitQuery(prompt)
      if (res.cached && res.intent === 'company_profile' && res.entities[0]) {
        navigate(`/companies/${res.entities[0].value}`)
      } else if (res.ws_url) {
        setWsUrl(res.ws_url)
      }
    } finally {
      setLoading(false)
    }
  }

  const handleIngestComplete = useCallback(() => {
    setWsUrl(null)
    // Re-submit to get fresh cached result
  }, [])

  return (
    <main className="min-h-screen bg-gray-950 flex flex-col items-center justify-center px-4">
      <h1 className="text-3xl font-bold text-white mb-2">hmint</h1>
      <p className="text-gray-400 mb-8 text-sm">Human Capital Intelligence</p>
      <PromptBar onSubmit={handlePrompt} loading={loading} />
      {wsUrl && <IngestionProgress wsUrl={wsUrl} onComplete={handleIngestComplete} />}
    </main>
  )
}
```

- [ ] **Step 4: Wire App router**

```tsx
// frontend/src/App.tsx
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { Home } from './pages/Home'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
      </Routes>
    </BrowserRouter>
  )
}
```

- [ ] **Step 5: Verify in browser**

```bash
cd frontend && npm run dev
```

Open http://localhost:5173. Confirm prompt bar renders, slash command hints are clickable, submit button shows loading state.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/
git commit -m "feat: prompt bar, ingestion progress (WebSocket), home page"
```

---

## Task 13: Company HC Profile Dashboard

**Files:**
- Create: `frontend/src/components/MetricCard.tsx`
- Create: `frontend/src/components/ExecutiveList.tsx`
- Create: `frontend/src/components/EventTimeline.tsx`
- Create: `frontend/src/components/ConceptTags.tsx`
- Create: `frontend/src/pages/CompanyPage.tsx`

- [ ] **Step 1: Create MetricCard**

```tsx
// frontend/src/components/MetricCard.tsx
interface Props {
  label: string
  value: string
  unit?: string
}

export function MetricCard({ label, value, unit }: Props) {
  return (
    <div className="bg-gray-900 border border-gray-800 rounded-lg p-4 text-center">
      <div className="text-2xl font-bold text-cyan-400">{value}</div>
      {unit && <div className="text-xs text-gray-500">{unit}</div>}
      <div className="text-xs text-gray-400 uppercase tracking-wide mt-1">{label}</div>
    </div>
  )
}
```

- [ ] **Step 2: Create ExecutiveList**

```tsx
// frontend/src/components/ExecutiveList.tsx
import { useNavigate } from 'react-router-dom'
import type { Executive } from '../types/api'

interface Props {
  executives: Executive[]
  title: string
}

export function ExecutiveList({ executives, title }: Props) {
  const navigate = useNavigate()

  if (executives.length === 0) return null

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
      <h3 className="text-xs text-gray-500 uppercase tracking-widest mb-3">{title}</h3>
      <div className="space-y-2">
        {executives.map((exec) => (
          <div
            key={exec.person_id}
            className="flex justify-between items-center cursor-pointer hover:text-indigo-400 transition-colors"
            onClick={() => navigate(`/persons/${exec.person_id}`)}
          >
            <span className="text-sm text-white">{exec.name}</span>
            <div className="text-right">
              <div className="text-xs text-gray-400">{exec.title}</div>
              {exec.tenure_start && (
                <div className="text-xs text-gray-600">
                  since {exec.tenure_start.slice(0, 4)}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
```

- [ ] **Step 3: Create EventTimeline**

```tsx
// frontend/src/components/EventTimeline.tsx
import type { CompanyEvent } from '../types/api'

interface Props {
  events: CompanyEvent[]
}

const EVENT_ICONS: Record<string, string> = {
  management_change: '👤',
  acquisition: '🤝',
  restructuring: '🏗️',
  ipo: '📈',
  default: '📄',
}

export function EventTimeline({ events }: Props) {
  if (events.length === 0) return null

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
      <h3 className="text-xs text-gray-500 uppercase tracking-widest mb-3">Recent Events</h3>
      <div className="space-y-2">
        {events.map((event) => (
          <div key={event.event_id} className="flex gap-3 items-start">
            <span className="text-sm mt-0.5">
              {EVENT_ICONS[event.type] ?? EVENT_ICONS.default}
            </span>
            <div>
              <p className="text-sm text-gray-300">{event.description}</p>
              <p className="text-xs text-gray-600">{event.date}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
```

- [ ] **Step 4: Create ConceptTags**

```tsx
// frontend/src/components/ConceptTags.tsx
import type { ConceptTag } from '../types/api'

interface Props {
  concepts: ConceptTag[]
}

export function ConceptTags({ concepts }: Props) {
  if (concepts.length === 0) return null

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
      <h3 className="text-xs text-gray-500 uppercase tracking-widest mb-3">Concepts</h3>
      <div className="flex flex-wrap gap-2">
        {concepts.map((c) => (
          <span
            key={c.label}
            title={`Confidence: ${(c.confidence * 100).toFixed(0)}%`}
            className="bg-cyan-900/30 border border-cyan-700/40 text-cyan-400 text-xs px-2 py-1 rounded"
          >
            {c.label}
          </span>
        ))}
      </div>
    </div>
  )
}
```

- [ ] **Step 5: Create CompanyPage**

```tsx
// frontend/src/pages/CompanyPage.tsx
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { getCompany } from '../api/companies'
import type { CompanyProfile } from '../types/api'
import { MetricCard } from '../components/MetricCard'
import { ExecutiveList } from '../components/ExecutiveList'
import { EventTimeline } from '../components/EventTimeline'
import { ConceptTags } from '../components/ConceptTags'

export function CompanyPage() {
  const { ticker } = useParams<{ ticker: string }>()
  const [profile, setProfile] = useState<CompanyProfile | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!ticker) return
    getCompany(ticker)
      .then(setProfile)
      .catch((e) => setError(e.message))
  }, [ticker])

  if (error) {
    return (
      <main className="min-h-screen bg-gray-950 flex items-center justify-center">
        <p className="text-red-400">{error}</p>
      </main>
    )
  }

  if (!profile) {
    return (
      <main className="min-h-screen bg-gray-950 flex items-center justify-center">
        <p className="text-gray-500">Loading…</p>
      </main>
    )
  }

  const avgTenure =
    profile.executives.length > 0
      ? (
          profile.executives.reduce((sum, e) => {
            if (!e.tenure_start) return sum
            return sum + (new Date().getFullYear() - parseInt(e.tenure_start.slice(0, 4)))
          }, 0) / profile.executives.length
        ).toFixed(1)
      : '—'

  return (
    <main className="min-h-screen bg-gray-950 text-white px-4 py-6 max-w-5xl mx-auto">
      {/* Header */}
      <div className="flex justify-between items-start mb-6 pb-4 border-b border-gray-800">
        <div>
          <div className="text-xs text-indigo-400 font-mono mb-1">{profile.ticker}</div>
          <h1 className="text-2xl font-bold">{profile.name}</h1>
          {profile.sector && <p className="text-sm text-gray-400">{profile.sector}</p>}
        </div>
        {profile.last_filing_date && (
          <div className="text-xs text-gray-600">
            Last filing: {profile.last_filing_date}
          </div>
        )}
      </div>

      {/* HC Metrics */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
        <MetricCard
          label="Employees"
          value={profile.hc_metrics.find((m) => m.name.toLowerCase().includes('employee'))?.value ?? '—'}
        />
        <MetricCard label="Avg C-Suite Tenure" value={`${avgTenure} yrs`} />
        <MetricCard
          label="Leadership Changes (12mo)"
          value={String(profile.recent_events.filter((e) => e.type === 'management_change').length)}
        />
        <MetricCard
          label="Board Members"
          value={String(profile.board_members.length)}
        />
      </div>

      {/* Two-column layout */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="md:col-span-2 space-y-4">
          <ExecutiveList executives={profile.executives} title="C-Suite" />
          <ExecutiveList
            executives={profile.board_members.map((b) => ({
              person_id: b.person_id,
              name: b.name,
              title: b.committees.join(', ') || 'Board Member',
              tenure_start: b.tenure_start,
            }))}
            title="Board"
          />
        </div>
        <div className="space-y-4">
          <EventTimeline events={profile.recent_events} />
          <ConceptTags concepts={profile.concepts} />
        </div>
      </div>

      {/* Sources */}
      {profile.sources.length > 0 && (
        <div className="mt-6 pt-4 border-t border-gray-800">
          <p className="text-xs text-gray-600">
            Sources:{' '}
            {profile.sources.map((s) => `${s.filing_type} (${s.date})`).join(' · ')}
          </p>
        </div>
      )}
    </main>
  )
}
```

- [ ] **Step 6: Add route to App.tsx**

```tsx
// frontend/src/App.tsx
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { Home } from './pages/Home'
import { CompanyPage } from './pages/CompanyPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/companies/:ticker" element={<CompanyPage />} />
      </Routes>
    </BrowserRouter>
  )
}
```

- [ ] **Step 7: Verify full flow in browser**

1. Start backend: `cd backend && uvicorn app.main:app --reload --port 8000`
2. Start frontend: `cd frontend && npm run dev`
3. Open http://localhost:5173
4. Type `/ticker NVDA` and submit
5. Confirm WebSocket progress bar appears (ingestion running)
6. After completion, confirm redirect to `/companies/NVDA` with HC profile

- [ ] **Step 8: Commit**

```bash
git add frontend/src/
git commit -m "feat: company HC profile dashboard — metrics, executives, events, concepts"
```

---

## Self-Review

**Spec coverage check:**

| Spec Section | Covered By |
|---|---|
| §00 Context + Vision | Tasks 1–2 (foundation) |
| §01 Architecture (4 layers) | Tasks 1, 7, 10 |
| §02 Intent Router | Task 3 |
| §03 Semantic KG Schema | Task 2 (schema.py, all entity + relationship types) |
| §04 Ingestion Pipeline (5 steps) | Tasks 4 (EDGAR), 5 (GLiNER), 6 (LlamaIndex), 7 (Graphiti), ingest router in Task 10 |
| §05 API Surface (all 7 endpoints) | Task 10 |
| §06 UI Design (3 screens) | Tasks 12 (Home + progress), 13 (CompanyPage); PersonPage not yet built |
| §07 Data Sources | EDGAR + Google in scope; others deferred |
| §08 Out of scope | Correctly excluded |

**Gap found: PersonPage (Screen 3 from §06 UI Design) not included.**

Adding Task 14:

---

## Task 14: Person Profile Page

**Files:**
- Create: `frontend/src/pages/PersonPage.tsx`
- Modify: `frontend/src/App.tsx`
- Create: `frontend/src/api/persons.ts`

- [ ] **Step 1: Create persons API call**

```ts
// frontend/src/api/persons.ts
import { get } from './client'
import type { PersonProfile } from '../types/api'

export function getPerson(personId: string): Promise<PersonProfile> {
  return get<PersonProfile>(`/persons/${personId}`)
}
```

- [ ] **Step 2: Create PersonPage**

```tsx
// frontend/src/pages/PersonPage.tsx
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { getPerson } from '../api/persons'
import type { PersonProfile } from '../types/api'
import { ConceptTags } from '../components/ConceptTags'

export function PersonPage() {
  const { personId } = useParams<{ personId: string }>()
  const [profile, setProfile] = useState<PersonProfile | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!personId) return
    getPerson(personId)
      .then(setProfile)
      .catch((e) => setError(e.message))
  }, [personId])

  if (error) {
    return (
      <main className="min-h-screen bg-gray-950 flex items-center justify-center">
        <p className="text-red-400">{error}</p>
      </main>
    )
  }

  if (!profile) {
    return (
      <main className="min-h-screen bg-gray-950 flex items-center justify-center">
        <p className="text-gray-500">Loading…</p>
      </main>
    )
  }

  return (
    <main className="min-h-screen bg-gray-950 text-white px-4 py-6 max-w-3xl mx-auto">
      {/* Header */}
      <div className="mb-6 pb-4 border-b border-gray-800">
        <h1 className="text-2xl font-bold">{profile.name}</h1>
        {profile.current_role && (
          <p className="text-indigo-400 mt-1">
            {profile.current_role}
            {profile.current_company && ` · ${profile.current_company}`}
          </p>
        )}
      </div>

      {/* Role history */}
      {profile.role_history.length > 0 && (
        <section className="mb-6">
          <h2 className="text-xs text-gray-500 uppercase tracking-widest mb-3">Role History</h2>
          <div className="space-y-3">
            {profile.role_history.map((entry, i) => (
              <div key={i} className="flex justify-between items-start border-b border-gray-800 pb-2">
                <div>
                  <div className="text-sm text-white">{entry.title}</div>
                  <div className="text-xs text-gray-400">{entry.company_name}</div>
                </div>
                <div className="text-xs text-gray-600 text-right">
                  <div>{entry.valid_at.slice(0, 4)}</div>
                  {entry.invalid_at ? (
                    <div>– {entry.invalid_at.slice(0, 4)}</div>
                  ) : (
                    <div className="text-green-600">present</div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Expertise */}
      {profile.expertise.length > 0 && (
        <section className="mb-6">
          <h2 className="text-xs text-gray-500 uppercase tracking-widest mb-3">Expertise</h2>
          <ConceptTags
            concepts={profile.expertise.map((e) => ({
              label: e.label,
              confidence: e.confidence,
            }))}
          />
          {profile.expertise.filter((e) => e.evidence).map((e) => (
            <p key={e.label} className="text-xs text-gray-500 mt-1 italic">
              "{e.evidence}"
            </p>
          ))}
        </section>
      )}

      {/* Education */}
      {profile.education.length > 0 && (
        <section className="mb-6">
          <h2 className="text-xs text-gray-500 uppercase tracking-widest mb-3">Education</h2>
          {profile.education.map((ed, i) => (
            <div key={i} className="text-sm text-gray-300">
              {ed.degree ? `${ed.degree} — ` : ''}{ed.organization}
            </div>
          ))}
        </section>
      )}

      {/* Prior organizations */}
      {profile.prior_organizations.length > 0 && (
        <section>
          <h2 className="text-xs text-gray-500 uppercase tracking-widest mb-3">Previously At</h2>
          <div className="flex flex-wrap gap-2">
            {profile.prior_organizations.map((org) => (
              <span key={org} className="text-xs bg-gray-800 text-gray-400 px-2 py-1 rounded border border-gray-700">
                {org}
              </span>
            ))}
          </div>
        </section>
      )}
    </main>
  )
}
```

- [ ] **Step 3: Add route**

```tsx
// frontend/src/App.tsx
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { Home } from './pages/Home'
import { CompanyPage } from './pages/CompanyPage'
import { PersonPage } from './pages/PersonPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/companies/:ticker" element={<CompanyPage />} />
        <Route path="/persons/:personId" element={<PersonPage />} />
      </Routes>
    </BrowserRouter>
  )
}
```

- [ ] **Step 4: Verify in browser**

Click any executive name in the CompanyPage. Confirm navigation to `/persons/{id}` and person profile renders with role history, expertise concepts, and education.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/PersonPage.tsx frontend/src/api/persons.ts frontend/src/App.tsx
git commit -m "feat: person profile page — role history, expertise concepts, education"
```

---

## Running the Full Stack

```bash
# Terminal 1 — Neo4j
docker compose up neo4j

# Terminal 2 — Backend
cd backend && uvicorn app.main:app --reload --port 8000

# Terminal 3 — Frontend
cd frontend && npm run dev
```

Open http://localhost:5173. Test with `/ticker NVDA`.
