# Knowledge Base Application Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor delapan-v3 from a due-diligence scraper into a general-purpose, project-scoped knowledge base with search/crawl/extract pipeline and JSON flat-file persistence.

**Architecture:** A free-form prompt drives an LLM-planned search/crawl/extract pipeline. Structured findings with provenance are persisted to per-project JSON files under `~/.delapan/<project>/`. FastAPI serves the API; typer provides the CLI.

**Tech Stack:** Python 3.11+, FastAPI, Pydantic v2, Tavily, Crawl4AI, Instructor + LiteLLM + Claude, typer

**Spec:** `docs/superpowers/specs/2026-04-01-knowledge-base-design.md`

---

### Task 1: Pydantic Data Models

**Files:**
- Create: `backend/app/models/__init__.py`
- Create: `backend/app/models/project.py`
- Create: `backend/app/models/exploration.py`
- Create: `backend/app/models/finding.py`
- Test: `backend/tests/test_models.py`

- [ ] **Step 1: Create models directory with `__init__.py`**

```python
# backend/app/models/__init__.py
from .project import Project
from .exploration import Exploration, Source, ExplorationPlan, SearchQuery
from .finding import Finding

__all__ = [
    "Project",
    "Exploration",
    "Source",
    "ExplorationPlan",
    "SearchQuery",
    "Finding",
]
```

- [ ] **Step 2: Write failing test for Project model**

```python
# backend/tests/test_models.py
from app.models import Project, Exploration, Source, Finding, ExplorationPlan, SearchQuery
from datetime import datetime, timezone


def test_project_creation():
    p = Project(name="test-project", description="A test")
    assert p.name == "test-project"
    assert p.description == "A test"
    assert p.id  # UUID auto-generated
    assert p.created_at
    assert p.settings == {}


def test_project_roundtrip_json():
    p = Project(name="test-project")
    data = p.model_dump_json()
    p2 = Project.model_validate_json(data)
    assert p2.id == p.id
    assert p2.name == p.name


def test_source_creation():
    s = Source(
        url="https://example.com/article",
        title="Example",
        domain="example.com",
        search_query="test query",
    )
    assert s.was_crawled is False
    assert s.crawled_at is None


def test_exploration_creation():
    e = Exploration(
        project_id="proj-123",
        prompt="What funding has Anduril raised?",
    )
    assert e.status == "pending"
    assert e.search_queries == []
    assert e.sources == []
    assert e.finding_count == 0
    assert e.completed_at is None


def test_exploration_roundtrip_json():
    e = Exploration(
        project_id="proj-123",
        prompt="test prompt",
        sources=[
            Source(url="https://a.com", domain="a.com", search_query="q1"),
        ],
    )
    data = e.model_dump_json()
    e2 = Exploration.model_validate_json(data)
    assert e2.id == e.id
    assert len(e2.sources) == 1
    assert e2.sources[0].url == "https://a.com"


def test_finding_creation():
    f = Finding(
        exploration_id="exp-123",
        project_id="proj-123",
        category="funding_round",
        title="Series E - $1.5B",
        content={"round_type": "Series E", "amount_usd": 1_500_000_000},
        confidence=0.9,
        provenance=[{"url": "https://source.com", "query": "anduril funding"}],
        extraction_model="anthropic/claude-sonnet-4-20250514",
    )
    assert f.category == "funding_round"
    assert f.tags == []


def test_finding_roundtrip_json():
    f = Finding(
        exploration_id="exp-123",
        project_id="proj-123",
        category="news",
        title="Anduril wins contract",
        content={"headline": "Anduril wins $1B contract"},
        confidence=0.8,
        provenance=[],
        extraction_model="anthropic/claude-sonnet-4-20250514",
    )
    data = f.model_dump_json()
    f2 = Finding.model_validate_json(data)
    assert f2.id == f.id
    assert f2.content["headline"] == "Anduril wins $1B contract"


def test_exploration_plan():
    plan = ExplorationPlan(
        search_queries=[
            SearchQuery(query="Anduril funding round", priority=1),
            SearchQuery(query="Anduril crunchbase", domain_filter="site:crunchbase.com", priority=2),
        ],
        extraction_prompt="Extract funding round information",
        expected_categories=["funding_round"],
        finding_title_hint="Funding round for {subject}",
    )
    assert len(plan.search_queries) == 2
    assert plan.search_queries[1].domain_filter == "site:crunchbase.com"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.models'`

- [ ] **Step 4: Implement Project model**

```python
# backend/app/models/project.py
from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class Project(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    name: str
    description: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    settings: dict = Field(default_factory=dict)
```

- [ ] **Step 5: Implement Exploration and Source models**

```python
# backend/app/models/exploration.py
from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class SearchQuery(BaseModel):
    query: str
    domain_filter: str = ""
    priority: int = 1
    max_results: int = 20


class Source(BaseModel):
    url: str
    title: str | None = None
    domain: str
    search_query: str
    was_crawled: bool = False
    crawled_at: datetime | None = None


class ExplorationPlan(BaseModel):
    search_queries: list[SearchQuery]
    extraction_prompt: str
    expected_categories: list[str]
    finding_title_hint: str


class Exploration(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    project_id: str
    prompt: str
    status: str = "pending"
    search_queries: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    finding_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None
```

- [ ] **Step 6: Implement Finding model**

```python
# backend/app/models/finding.py
from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class Finding(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    exploration_id: str
    project_id: str
    category: str
    title: str
    content: dict
    confidence: float = 0.0
    provenance: list[dict] = Field(default_factory=list)
    extraction_model: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    tags: list[str] = Field(default_factory=list)
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_models.py -v`
Expected: All 8 tests PASS

- [ ] **Step 8: Commit**

```bash
git add backend/app/models/ backend/tests/test_models.py
git commit -m "feat: add Pydantic data models for Project, Exploration, Finding"
```

---

### Task 2: ProjectStore (JSON Persistence)

**Files:**
- Create: `backend/app/store/__init__.py`
- Create: `backend/app/store/project_store.py`
- Test: `backend/tests/test_store.py`

- [ ] **Step 1: Write failing tests for ProjectStore**

```python
# backend/tests/test_store.py
import shutil
from pathlib import Path

import pytest

from app.models import Project, Exploration, Source, Finding
from app.store.project_store import ProjectStore


@pytest.fixture
def tmp_store(tmp_path):
    """Create a ProjectStore using a temp directory instead of ~/.delapan."""
    store = ProjectStore(base_dir=tmp_path)
    return store


class TestProjectCRUD:
    def test_create_project(self, tmp_store):
        project = tmp_store.create_project("my-project", description="Test project")
        assert project.name == "my-project"
        assert project.description == "Test project"
        # Check file was written
        project_file = tmp_store.base_dir / "my-project" / "project.json"
        assert project_file.exists()

    def test_create_duplicate_project_raises(self, tmp_store):
        tmp_store.create_project("my-project")
        with pytest.raises(ValueError, match="already exists"):
            tmp_store.create_project("my-project")

    def test_list_projects_empty(self, tmp_store):
        assert tmp_store.list_projects() == []

    def test_list_projects(self, tmp_store):
        tmp_store.create_project("alpha")
        tmp_store.create_project("beta")
        projects = tmp_store.list_projects()
        names = [p.name for p in projects]
        assert "alpha" in names
        assert "beta" in names

    def test_get_project(self, tmp_store):
        tmp_store.create_project("my-project", description="Hello")
        project = tmp_store.get_project("my-project")
        assert project.name == "my-project"
        assert project.description == "Hello"

    def test_get_project_not_found(self, tmp_store):
        with pytest.raises(FileNotFoundError):
            tmp_store.get_project("nope")


class TestExplorations:
    def test_save_and_list_explorations(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(project_id="proj", prompt="test prompt")
        tmp_store.save_exploration("proj", exp)

        explorations = tmp_store.list_explorations("proj")
        assert len(explorations) == 1
        assert explorations[0].prompt == "test prompt"

    def test_get_exploration(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(
            project_id="proj",
            prompt="test",
            sources=[Source(url="https://a.com", domain="a.com", search_query="q")],
        )
        tmp_store.save_exploration("proj", exp)

        loaded = tmp_store.get_exploration("proj", exp.id)
        assert loaded.id == exp.id
        assert len(loaded.sources) == 1


class TestFindings:
    def test_save_and_load_findings(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(project_id="proj", prompt="test")
        tmp_store.save_exploration("proj", exp)

        findings = [
            Finding(
                exploration_id=exp.id,
                project_id="proj",
                category="funding_round",
                title="Series A",
                content={"amount": 10_000_000},
                confidence=0.8,
                extraction_model="test-model",
            ),
            Finding(
                exploration_id=exp.id,
                project_id="proj",
                category="news",
                title="Launch announcement",
                content={"headline": "Company launches"},
                confidence=0.7,
                extraction_model="test-model",
            ),
        ]
        tmp_store.save_findings("proj", exp.id, findings)

        # Load all findings for project
        all_findings = tmp_store.search_findings("proj")
        assert len(all_findings) == 2

    def test_search_findings_by_category(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(project_id="proj", prompt="test")
        tmp_store.save_exploration("proj", exp)

        findings = [
            Finding(
                exploration_id=exp.id,
                project_id="proj",
                category="funding_round",
                title="Series A",
                content={"amount": 10_000_000},
                confidence=0.8,
                extraction_model="test-model",
            ),
            Finding(
                exploration_id=exp.id,
                project_id="proj",
                category="news",
                title="Launch",
                content={"headline": "Company launches"},
                confidence=0.7,
                extraction_model="test-model",
            ),
        ]
        tmp_store.save_findings("proj", exp.id, findings)

        funding = tmp_store.search_findings("proj", category="funding_round")
        assert len(funding) == 1
        assert funding[0].category == "funding_round"

    def test_search_findings_by_query(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(project_id="proj", prompt="test")
        tmp_store.save_exploration("proj", exp)

        findings = [
            Finding(
                exploration_id=exp.id,
                project_id="proj",
                category="funding_round",
                title="Series A - $10M",
                content={"amount": 10_000_000, "round_type": "Series A"},
                confidence=0.8,
                extraction_model="test-model",
            ),
        ]
        tmp_store.save_findings("proj", exp.id, findings)

        results = tmp_store.search_findings("proj", query="Series A")
        assert len(results) == 1

    def test_search_findings_by_tags(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(project_id="proj", prompt="test")
        tmp_store.save_exploration("proj", exp)

        findings = [
            Finding(
                exploration_id=exp.id,
                project_id="proj",
                category="news",
                title="Tagged finding",
                content={"headline": "test"},
                confidence=0.7,
                extraction_model="test-model",
                tags=["important", "verified"],
            ),
            Finding(
                exploration_id=exp.id,
                project_id="proj",
                category="news",
                title="Untagged finding",
                content={"headline": "other"},
                confidence=0.5,
                extraction_model="test-model",
            ),
        ]
        tmp_store.save_findings("proj", exp.id, findings)

        tagged = tmp_store.search_findings("proj", tags=["important"])
        assert len(tagged) == 1
        assert tagged[0].title == "Tagged finding"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_store.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.store'`

- [ ] **Step 3: Implement ProjectStore**

```python
# backend/app/store/__init__.py
from .project_store import ProjectStore

__all__ = ["ProjectStore"]
```

```python
# backend/app/store/project_store.py
from pathlib import Path

from app.models import Project, Exploration, Finding


_DEFAULT_BASE_DIR = Path.home() / ".delapan"


class ProjectStore:
    def __init__(self, base_dir: Path | None = None):
        self.base_dir = base_dir or _DEFAULT_BASE_DIR
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _project_dir(self, name: str) -> Path:
        return self.base_dir / name

    def create_project(self, name: str, description: str | None = None) -> Project:
        project_dir = self._project_dir(name)
        if project_dir.exists():
            raise ValueError(f"Project '{name}' already exists")
        project_dir.mkdir(parents=True)
        (project_dir / "explorations").mkdir()
        (project_dir / "findings").mkdir()

        project = Project(name=name, description=description)
        (project_dir / "project.json").write_text(
            project.model_dump_json(indent=2), encoding="utf-8"
        )
        return project

    def list_projects(self) -> list[Project]:
        projects = []
        for path in sorted(self.base_dir.iterdir()):
            project_file = path / "project.json"
            if project_file.exists():
                projects.append(
                    Project.model_validate_json(project_file.read_text(encoding="utf-8"))
                )
        return projects

    def get_project(self, name: str) -> Project:
        project_file = self._project_dir(name) / "project.json"
        if not project_file.exists():
            raise FileNotFoundError(f"Project '{name}' not found")
        return Project.model_validate_json(project_file.read_text(encoding="utf-8"))

    def save_exploration(self, project_name: str, exploration: Exploration) -> None:
        exp_dir = self._project_dir(project_name) / "explorations"
        date_prefix = exploration.created_at.strftime("%Y-%m-%d")
        filename = f"{date_prefix}-{exploration.id}.json"
        (exp_dir / filename).write_text(
            exploration.model_dump_json(indent=2), encoding="utf-8"
        )

    def list_explorations(self, project_name: str) -> list[Exploration]:
        exp_dir = self._project_dir(project_name) / "explorations"
        if not exp_dir.exists():
            return []
        explorations = []
        for path in sorted(exp_dir.glob("*.json")):
            explorations.append(
                Exploration.model_validate_json(path.read_text(encoding="utf-8"))
            )
        return explorations

    def get_exploration(self, project_name: str, exploration_id: str) -> Exploration:
        exp_dir = self._project_dir(project_name) / "explorations"
        for path in exp_dir.glob(f"*-{exploration_id}.json"):
            return Exploration.model_validate_json(path.read_text(encoding="utf-8"))
        raise FileNotFoundError(
            f"Exploration '{exploration_id}' not found in project '{project_name}'"
        )

    def save_findings(
        self, project_name: str, exploration_id: str, findings: list[Finding]
    ) -> None:
        findings_dir = self._project_dir(project_name) / "findings" / exploration_id
        findings_dir.mkdir(parents=True, exist_ok=True)
        for i, finding in enumerate(findings, start=1):
            filename = f"finding-{i:03d}.json"
            (findings_dir / filename).write_text(
                finding.model_dump_json(indent=2), encoding="utf-8"
            )

    def search_findings(
        self,
        project_name: str,
        query: str | None = None,
        category: str | None = None,
        tags: list[str] | None = None,
    ) -> list[Finding]:
        findings_dir = self._project_dir(project_name) / "findings"
        if not findings_dir.exists():
            return []

        all_findings: list[Finding] = []
        for exp_dir in sorted(findings_dir.iterdir()):
            if not exp_dir.is_dir():
                continue
            for path in sorted(exp_dir.glob("finding-*.json")):
                finding = Finding.model_validate_json(
                    path.read_text(encoding="utf-8")
                )
                all_findings.append(finding)

        # Apply filters
        results = all_findings
        if category:
            results = [f for f in results if f.category == category]
        if tags:
            tag_set = set(tags)
            results = [f for f in results if tag_set.intersection(f.tags)]
        if query:
            query_lower = query.lower()
            results = [
                f
                for f in results
                if query_lower in f.title.lower()
                or query_lower in str(f.content).lower()
            ]
        return results
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_store.py -v`
Expected: All 10 tests PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/store/ backend/tests/test_store.py
git commit -m "feat: add ProjectStore with JSON flat-file persistence"
```

---

### Task 3: Update Config and Dependencies

**Files:**
- Modify: `backend/app/config.py`
- Modify: `pyproject.toml`

- [ ] **Step 1: Update config.py — remove DB settings, add store settings**

Replace the full contents of `backend/app/config.py` with:

```python
# backend/app/config.py
from pathlib import Path

from pydantic_settings import BaseSettings

_env_file = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    # API keys
    anthropic_api_key: str = ""
    tavily_api_key: str = ""

    # LLM
    default_llm_model: str = "anthropic/claude-sonnet-4-20250514"
    fallback_llm_model: str = "anthropic/claude-haiku-3-5-20241022"
    llm_temperature: float = 0.0

    # Search
    search_depth: str = "advanced"
    default_max_results_per_query: int = 20
    fallback_result_threshold: int = 5
    expansion_result_threshold: int = 3

    # Crawling
    max_pages_per_facet: int = 15
    max_concurrent_crawls: int = 5
    crawl_timeout_seconds: int = 30

    # Extraction
    max_content_per_page: int = 100_000
    max_concurrent_extractions: int = 10

    # Merging
    fuzzy_match_threshold: float = 0.85
    min_confidence_threshold: float = 0.2

    # Store
    store_base_dir: str = str(Path.home() / ".delapan")

    model_config = {"env_file": str(_env_file), "extra": "ignore"}


settings = Settings()
```

- [ ] **Step 2: Update pyproject.toml — remove DB deps, add typer**

Replace the full contents of `pyproject.toml` with:

```toml
[build-system]
requires = ["setuptools>=75.0"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "delapan"
version = "0.3.0"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.30",
    "pydantic>=2.7",
    "pydantic-settings>=2.3",
    "litellm>=1.40",
    "instructor>=1.7",
    "tavily-python>=0.5",
    "crawl4ai>=0.8",
    "httpx>=0.27",
    "python-dotenv>=1.0",
    "typer>=0.12",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.2",
    "pytest-asyncio>=0.23",
    "httpx>=0.27",
]

[project.scripts]
delapan = "app.cli.main:app"

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["backend/tests"]
```

- [ ] **Step 3: Run existing model and store tests to verify nothing broke**

Run: `cd backend && python -m pytest tests/test_models.py tests/test_store.py -v`
Expected: All tests PASS

- [ ] **Step 4: Commit**

```bash
git add backend/app/config.py pyproject.toml
git commit -m "chore: update config and deps for knowledge base (drop DB, add typer)"
```

---

### Task 4: LLM Query Planner

**Files:**
- Create: `backend/app/services/planner.py`
- Test: `backend/tests/test_planner.py`

- [ ] **Step 1: Write failing tests for PlannerService**

```python
# backend/tests/test_planner.py
import json
from unittest.mock import AsyncMock, patch

import pytest

from app.models.exploration import ExplorationPlan, SearchQuery
from app.services.planner import PlannerService


@pytest.fixture
def planner():
    return PlannerService()


def _mock_plan_response():
    """Return a realistic ExplorationPlan that the LLM would produce."""
    return ExplorationPlan(
        search_queries=[
            SearchQuery(query="Anduril funding round investors raised", priority=1),
            SearchQuery(query="Anduril Series E valuation 2024", priority=1),
            SearchQuery(
                query="Anduril crunchbase funding",
                domain_filter="site:crunchbase.com",
                priority=2,
            ),
        ],
        extraction_prompt=(
            "Extract funding round information from the text. "
            "For each round found, extract: round_type, amount_usd, date, "
            "investors (list), and valuation if mentioned."
        ),
        expected_categories=["funding_round"],
        finding_title_hint="{round_type} - ${amount_usd}",
    )


@pytest.mark.asyncio
async def test_plan_returns_exploration_plan(planner):
    mock_plan = _mock_plan_response()
    with patch.object(planner, "_call_llm", new_callable=AsyncMock, return_value=mock_plan):
        plan = await planner.plan("What funding has Anduril raised?")

    assert isinstance(plan, ExplorationPlan)
    assert len(plan.search_queries) == 3
    assert plan.search_queries[0].priority == 1
    assert "funding" in plan.extraction_prompt.lower()
    assert plan.expected_categories == ["funding_round"]


@pytest.mark.asyncio
async def test_plan_includes_domain_filters(planner):
    mock_plan = _mock_plan_response()
    with patch.object(planner, "_call_llm", new_callable=AsyncMock, return_value=mock_plan):
        plan = await planner.plan("What funding has Anduril raised?")

    domain_queries = [q for q in plan.search_queries if q.domain_filter]
    assert len(domain_queries) >= 1


@pytest.mark.asyncio
async def test_plan_handles_broad_prompt(planner):
    mock_plan = ExplorationPlan(
        search_queries=[
            SearchQuery(query="Anduril defense technology company overview", priority=1),
            SearchQuery(query="Anduril products autonomous systems", priority=1),
            SearchQuery(query="Anduril news 2024 2025", priority=2),
        ],
        extraction_prompt=(
            "Extract key facts about the company: products, leadership, "
            "recent developments, and strategic direction."
        ),
        expected_categories=["company_info", "product", "news"],
        finding_title_hint="{category}: {summary}",
    )
    with patch.object(planner, "_call_llm", new_callable=AsyncMock, return_value=mock_plan):
        plan = await planner.plan("Tell me about Anduril")

    assert len(plan.expected_categories) > 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_planner.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.planner'`

- [ ] **Step 3: Implement PlannerService**

```python
# backend/app/services/planner.py
import instructor
import litellm

from app.config import settings
from app.models.exploration import ExplorationPlan


_SYSTEM_PROMPT = """\
You are a search query planner. Given a user's research prompt, produce a structured \
search plan.

Generate search queries that will find relevant information on the web. \
Include 3-6 queries with priority levels:
- Priority 1: Core queries that directly address the prompt (always run)
- Priority 2: Supplementary queries for additional context (run if few results from P1)

For each query, optionally include a domain_filter (e.g., "site:crunchbase.com") \
if a specific site is particularly relevant.

Also provide:
- An extraction_prompt: instructions for an LLM that will read crawled web pages and \
extract structured findings. Be specific about what fields to extract.
- expected_categories: short labels for the types of findings expected \
(e.g., "funding_round", "person_role", "company_info")
- finding_title_hint: a template string for generating human-readable finding titles

Keep queries focused and specific. Prefer exact phrases in quotes for names."""


class PlannerService:
    def __init__(self):
        self._client = instructor.from_litellm(litellm.acompletion)

    async def plan(self, prompt: str) -> ExplorationPlan:
        return await self._call_llm(prompt)

    async def _call_llm(self, prompt: str) -> ExplorationPlan:
        return await self._client.chat.completions.create(
            model=settings.default_llm_model,
            response_model=ExplorationPlan,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=settings.llm_temperature,
            max_retries=2,
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_planner.py -v`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/planner.py backend/tests/test_planner.py
git commit -m "feat: add LLM query planner for exploration search planning"
```

---

### Task 5: Adapt Existing Services (QueryEngine, ExtractorService, FindingMerger)

**Files:**
- Modify: `backend/app/services/query_engine.py`
- Modify: `backend/app/services/extractor.py`
- Modify: `backend/app/services/merger.py`
- Test: `backend/tests/test_services_adapted.py`

- [ ] **Step 1: Write failing tests for adapted services**

```python
# backend/tests/test_services_adapted.py
from unittest.mock import AsyncMock, patch
from dataclasses import dataclass

import pytest

from app.models.exploration import SearchQuery
from app.services.query_engine import QueryEngine
from app.services.extractor import ExtractorService
from app.services.merger import FindingMerger
from app.models.finding import Finding


@pytest.mark.asyncio
async def test_query_engine_run_from_search_queries():
    """QueryEngine.run_queries accepts list[SearchQuery] instead of requiring company/persons."""
    mock_search = AsyncMock()
    mock_search.search = AsyncMock(
        return_value=[
            {"title": "Result 1", "url": "https://a.com", "content": "snippet 1"},
            {"title": "Result 2", "url": "https://b.com", "content": "snippet 2"},
        ]
    )
    engine = QueryEngine(search_service=mock_search)
    queries = [
        SearchQuery(query="Anduril funding round", priority=1),
        SearchQuery(query="Anduril crunchbase", domain_filter="site:crunchbase.com", priority=2),
    ]
    results = await engine.run_queries(queries)
    assert len(results) >= 1
    # Should have called search at least once (priority 1)
    assert mock_search.search.call_count >= 1


@pytest.mark.asyncio
async def test_query_engine_deduplicates_by_url():
    """Results with the same URL from different queries are deduplicated."""
    mock_search = AsyncMock()
    mock_search.search = AsyncMock(
        return_value=[
            {"title": "Same", "url": "https://a.com", "content": "snippet"},
        ]
    )
    engine = QueryEngine(search_service=mock_search)
    queries = [
        SearchQuery(query="query one", priority=1),
        SearchQuery(query="query two", priority=1),
    ]
    results = await engine.run_queries(queries)
    urls = [r["url"] for r in results]
    assert urls.count("https://a.com") == 1


@pytest.mark.asyncio
async def test_extractor_extract_findings():
    """ExtractorService.extract_findings returns list of dicts from dynamic prompt."""
    extractor = ExtractorService()
    mock_result = [
        {"round_type": "Series A", "amount_usd": 10_000_000, "confidence": 0.9},
    ]
    with patch.object(extractor, "_extract", new_callable=AsyncMock, return_value=mock_result):
        result = await extractor.extract_findings(
            content="Anduril raised $10M in Series A...",
            extraction_prompt="Extract funding round information",
            source_url="https://example.com",
            source_query="anduril funding",
        )
    assert result.findings == mock_result
    assert result.source_url == "https://example.com"


def test_merger_merge_findings_generic():
    """FindingMerger.merge_findings works with Finding objects using fuzzy title match."""
    merger = FindingMerger()
    findings = [
        Finding(
            exploration_id="e1",
            project_id="p1",
            category="funding_round",
            title="Series A - $10M",
            content={"round_type": "Series A", "amount_usd": 10_000_000},
            confidence=0.8,
            extraction_model="test",
            provenance=[{"url": "https://a.com", "query": "q1"}],
        ),
        Finding(
            exploration_id="e1",
            project_id="p1",
            category="funding_round",
            title="Series A - $10M round",
            content={"round_type": "Series A", "amount_usd": 10_000_000, "date": "2024-01"},
            confidence=0.9,
            extraction_model="test",
            provenance=[{"url": "https://b.com", "query": "q2"}],
        ),
        Finding(
            exploration_id="e1",
            project_id="p1",
            category="news",
            title="Anduril wins contract",
            content={"headline": "Anduril wins $1B contract"},
            confidence=0.7,
            extraction_model="test",
            provenance=[{"url": "https://c.com", "query": "q3"}],
        ),
    ]
    merged = merger.merge_findings(findings)
    # The two Series A findings should merge; news stays separate
    assert len(merged) == 2
    categories = [f.category for f in merged]
    assert "funding_round" in categories
    assert "news" in categories
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_services_adapted.py -v`
Expected: FAIL — `AttributeError: 'QueryEngine' object has no attribute 'run_queries'`

- [ ] **Step 3: Add `run_queries` method to QueryEngine**

Add this method to the `QueryEngine` class in `backend/app/services/query_engine.py`, after the existing `run` method:

```python
    async def run_queries(self, search_queries: list) -> list[dict]:
        """Run a list of SearchQuery objects (from ExplorationPlan).

        Uses the same priority-based tiered execution as run(), but accepts
        SearchQuery models directly instead of requiring company/persons templates.
        """
        from app.models.exploration import SearchQuery as SQ

        by_priority: dict[int, list[SQ]] = {}
        for sq in search_queries:
            by_priority.setdefault(sq.priority, []).append(sq)

        seen_urls: set[str] = set()
        all_results: list[dict] = []

        for priority in sorted(by_priority.keys()):
            if priority == 2 and len(all_results) >= self._fallback_threshold:
                continue
            if priority == 3 and len(all_results) >= self._expansion_threshold:
                continue

            queries = by_priority[priority]
            for sq in queries:
                query_str = sq.query
                if sq.domain_filter:
                    query_str = f"{query_str} {sq.domain_filter}"
                results = await self._search.search(query_str, max_results=sq.max_results)
                for r in results:
                    url = r.get("url", "")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        r["_source_query"] = sq.query
                        all_results.append(r)

        return all_results
```

- [ ] **Step 4: Add `extract_findings` method to ExtractorService**

Add this method to the `ExtractorService` class in `backend/app/services/extractor.py`, after the existing `extract_page` method:

```python
    async def extract_findings(
        self,
        content: str,
        extraction_prompt: str,
        source_url: str = "",
        source_query: str = "",
        use_fallback: bool = False,
        max_content_length: int | None = None,
    ) -> "ExtractionResult":
        """Extract findings as list of dicts using a dynamic prompt.

        Unlike extract_page which uses a typed response_model, this returns
        unstructured dicts — the extraction_prompt tells the LLM what to extract.
        """
        max_len = max_content_length or settings.max_content_per_page
        truncated = content[:max_len]
        model = self.fallback_model if use_fallback else self.default_model

        try:
            findings = await self._extract(
                content=truncated,
                response_model=list[dict],
                prompt=extraction_prompt,
                use_fallback=use_fallback,
            )
        except Exception:
            findings = []

        return ExtractionResult(
            findings=findings if isinstance(findings, list) else [],
            source_url=source_url,
            source_query=source_query,
            token_count=len(truncated) // 4,
            model_used=model,
        )
```

Also add the missing import at the top of extractor.py if not present:

```python
from app.config import settings
```

- [ ] **Step 5: Add `merge_findings` method to FindingMerger**

Add this method to the `FindingMerger` class in `backend/app/services/merger.py`:

```python
    def merge_findings(self, findings: list) -> list:
        """Merge Finding objects by category, using fuzzy title matching.

        This is the general-purpose merge for the knowledge base — it groups
        findings by category and merges those with similar titles within each group.
        """
        from app.models.finding import Finding

        by_category: dict[str, list[Finding]] = {}
        for f in findings:
            by_category.setdefault(f.category, []).append(f)

        merged: list[Finding] = []
        for category, group in by_category.items():
            # Build clusters of similar-titled findings
            clusters: list[list[Finding]] = []
            for finding in group:
                placed = False
                for cluster in clusters:
                    if self._similar(finding.title, cluster[0].title):
                        cluster.append(finding)
                        placed = True
                        break
                if not placed:
                    clusters.append([finding])

            # Consolidate each cluster
            for cluster in clusters:
                if len(cluster) == 1:
                    merged.append(cluster[0])
                else:
                    best = max(cluster, key=lambda f: sum(1 for v in f.content.values() if v is not None))
                    # Merge content from all cluster members
                    merged_content = dict(best.content)
                    merged_provenance = list(best.provenance)
                    max_confidence = best.confidence
                    for other in cluster:
                        if other is best:
                            continue
                        for k, v in other.content.items():
                            if k not in merged_content or merged_content[k] is None:
                                merged_content[k] = v
                        merged_provenance.extend(other.provenance)
                        max_confidence = max(max_confidence, other.confidence)
                    merged.append(
                        best.model_copy(
                            update={
                                "content": merged_content,
                                "provenance": merged_provenance,
                                "confidence": max_confidence,
                            }
                        )
                    )
        return merged
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_services_adapted.py -v`
Expected: All 4 tests PASS

- [ ] **Step 7: Run all tests to check for regressions**

Run: `cd backend && python -m pytest tests/test_models.py tests/test_store.py tests/test_services_adapted.py -v`
Expected: All tests PASS

- [ ] **Step 8: Commit**

```bash
git add backend/app/services/query_engine.py backend/app/services/extractor.py backend/app/services/merger.py backend/tests/test_services_adapted.py
git commit -m "feat: adapt QueryEngine, ExtractorService, FindingMerger for general-purpose KB"
```

---

### Task 6: ExplorationEngine

**Files:**
- Create: `backend/app/engine/__init__.py`
- Create: `backend/app/engine/exploration.py`
- Test: `backend/tests/test_exploration_engine.py`

- [ ] **Step 1: Write failing tests for ExplorationEngine**

```python
# backend/tests/test_exploration_engine.py
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from pathlib import Path

import pytest

from app.engine.exploration import ExplorationEngine
from app.models import Project, Exploration, Finding, ExplorationPlan, SearchQuery
from app.store.project_store import ProjectStore


@pytest.fixture
def tmp_store(tmp_path):
    store = ProjectStore(base_dir=tmp_path)
    store.create_project("test-proj")
    return store


@pytest.fixture
def mock_plan():
    return ExplorationPlan(
        search_queries=[
            SearchQuery(query="Anduril funding round", priority=1),
        ],
        extraction_prompt="Extract funding round details",
        expected_categories=["funding_round"],
        finding_title_hint="{round_type} - ${amount_usd}",
    )


@pytest.fixture
def mock_search_results():
    return [
        {
            "title": "Anduril Raises $1.5B",
            "url": "https://techcrunch.com/anduril",
            "content": "Anduril raised $1.5B in Series E",
            "_source_query": "Anduril funding round",
        },
    ]


@pytest.fixture
def mock_crawl_results():
    return ["Anduril Industries announced a $1.5 billion Series E funding round led by Founders Fund..."]


@pytest.fixture
def mock_extraction_findings():
    return [
        {"round_type": "Series E", "amount_usd": 1_500_000_000, "investors": ["Founders Fund"], "confidence": 0.9},
    ]


@pytest.mark.asyncio
async def test_exploration_engine_full_pipeline(
    tmp_store, mock_plan, mock_search_results, mock_crawl_results, mock_extraction_findings
):
    engine = ExplorationEngine(store=tmp_store)

    with (
        patch.object(engine._planner, "plan", new_callable=AsyncMock, return_value=mock_plan),
        patch.object(engine._query_engine, "run_queries", new_callable=AsyncMock, return_value=mock_search_results),
        patch.object(engine._crawler, "crawl_many", new_callable=AsyncMock, return_value=mock_crawl_results),
        patch.object(engine._extractor, "extract_findings", new_callable=AsyncMock) as mock_extract,
    ):
        from app.services.extractor import ExtractionResult
        mock_extract.return_value = ExtractionResult(
            findings=mock_extraction_findings,
            source_url="https://techcrunch.com/anduril",
            source_query="Anduril funding round",
            model_used="test-model",
        )

        exploration = await engine.run("test-proj", "What funding has Anduril raised?")

    assert exploration.status == "completed"
    assert exploration.finding_count >= 1
    assert exploration.completed_at is not None
    assert len(exploration.sources) == 1
    assert exploration.sources[0].url == "https://techcrunch.com/anduril"

    # Verify findings were persisted
    findings = tmp_store.search_findings("test-proj")
    assert len(findings) >= 1
    assert findings[0].category == "funding_round"


@pytest.mark.asyncio
async def test_exploration_engine_handles_no_results(tmp_store, mock_plan):
    engine = ExplorationEngine(store=tmp_store)

    with (
        patch.object(engine._planner, "plan", new_callable=AsyncMock, return_value=mock_plan),
        patch.object(engine._query_engine, "run_queries", new_callable=AsyncMock, return_value=[]),
    ):
        exploration = await engine.run("test-proj", "Something with no results")

    assert exploration.status == "completed"
    assert exploration.finding_count == 0


@pytest.mark.asyncio
async def test_exploration_engine_progress_callback(tmp_store, mock_plan, mock_search_results):
    engine = ExplorationEngine(store=tmp_store)
    progress_events = []

    async def on_progress(status: str):
        progress_events.append(status)

    with (
        patch.object(engine._planner, "plan", new_callable=AsyncMock, return_value=mock_plan),
        patch.object(engine._query_engine, "run_queries", new_callable=AsyncMock, return_value=mock_search_results),
        patch.object(engine._crawler, "crawl_many", new_callable=AsyncMock, return_value=[""]),
        patch.object(engine._extractor, "extract_findings", new_callable=AsyncMock) as mock_extract,
    ):
        from app.services.extractor import ExtractionResult
        mock_extract.return_value = ExtractionResult(findings=[], source_url="", source_query="", model_used="test")

        await engine.run("test-proj", "test", on_progress=on_progress)

    assert "planning" in progress_events
    assert "searching" in progress_events
    assert "complete" in progress_events
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_exploration_engine.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.engine'`

- [ ] **Step 3: Implement ExplorationEngine**

```python
# backend/app/engine/__init__.py
from .exploration import ExplorationEngine

__all__ = ["ExplorationEngine"]
```

```python
# backend/app/engine/exploration.py
import asyncio
from datetime import datetime, timezone
from typing import Callable, Awaitable
from urllib.parse import urlparse

from app.config import settings
from app.models import Exploration, Finding, Source, ExplorationPlan
from app.services.crawler import CrawlerService
from app.services.extractor import ExtractorService
from app.services.merger import FindingMerger
from app.services.planner import PlannerService
from app.services.query_engine import QueryEngine
from app.store.project_store import ProjectStore


class ExplorationEngine:
    def __init__(self, store: ProjectStore | None = None):
        self._store = store or ProjectStore()
        self._planner = PlannerService()
        self._query_engine = QueryEngine()
        self._crawler = CrawlerService()
        self._extractor = ExtractorService()
        self._merger = FindingMerger()

    async def run(
        self,
        project_name: str,
        prompt: str,
        on_progress: Callable[[str], Awaitable[None]] | None = None,
    ) -> Exploration:
        async def _progress(status: str) -> None:
            if on_progress:
                await on_progress(status)

        exploration = Exploration(project_id=project_name, prompt=prompt, status="running")

        try:
            # Phase 1: Plan
            await _progress("planning")
            plan = await self._planner.plan(prompt)
            exploration.search_queries = [sq.query for sq in plan.search_queries]

            # Phase 2: Search
            await _progress("searching")
            search_results = await self._query_engine.run_queries(plan.search_queries)

            if not search_results:
                exploration.status = "completed"
                exploration.finding_count = 0
                exploration.completed_at = datetime.now(timezone.utc)
                self._store.save_exploration(project_name, exploration)
                await _progress("complete")
                return exploration

            # Build sources
            sources = []
            urls = []
            url_to_query: dict[str, str] = {}
            for r in search_results:
                url = r.get("url", "")
                if not url:
                    continue
                urls.append(url)
                url_to_query[url] = r.get("_source_query", "")
                sources.append(
                    Source(
                        url=url,
                        title=r.get("title"),
                        domain=urlparse(url).netloc,
                        search_query=r.get("_source_query", ""),
                    )
                )

            # Phase 3: Crawl
            await _progress("crawling")
            max_pages = settings.max_pages_per_facet
            crawl_results = await self._crawler.crawl_many(urls[:max_pages])

            # Mark crawled sources
            for i, content in enumerate(crawl_results):
                if i < len(sources) and content:
                    sources[i].was_crawled = True
                    sources[i].crawled_at = datetime.now(timezone.utc)

            exploration.sources = sources

            # Phase 4: Extract
            await _progress("extracting")
            all_raw_findings: list[dict] = []
            extract_tasks = []
            crawled_urls: list[str] = []

            for i, content in enumerate(crawl_results):
                if not content or i >= len(urls):
                    continue
                url = urls[i]
                query = url_to_query.get(url, "")
                crawled_urls.append(url)
                extract_tasks.append(
                    self._extractor.extract_findings(
                        content=content,
                        extraction_prompt=plan.extraction_prompt,
                        source_url=url,
                        source_query=query,
                    )
                )

            extraction_results = await asyncio.gather(*extract_tasks, return_exceptions=True)

            # Phase 5: Build Finding objects
            findings: list[Finding] = []
            for ext_result in extraction_results:
                if isinstance(ext_result, Exception):
                    continue
                for raw in ext_result.findings:
                    confidence = raw.pop("confidence", 0.7) if isinstance(raw, dict) else 0.7
                    # Determine category from expected_categories or content
                    category = plan.expected_categories[0] if plan.expected_categories else "general"
                    if isinstance(raw, dict) and "category" in raw:
                        category = raw.pop("category")

                    title = _build_title(raw, plan.finding_title_hint) if isinstance(raw, dict) else str(raw)

                    findings.append(
                        Finding(
                            exploration_id=exploration.id,
                            project_id=project_name,
                            category=category,
                            title=title,
                            content=raw if isinstance(raw, dict) else {"value": raw},
                            confidence=float(confidence),
                            provenance=[{"url": ext_result.source_url, "query": ext_result.source_query}],
                            extraction_model=ext_result.model_used,
                        )
                    )

            # Phase 6: Merge
            await _progress("merging")
            if findings:
                findings = self._merger.merge_findings(findings)

            # Phase 7: Persist
            await _progress("saving")
            exploration.finding_count = len(findings)
            exploration.status = "completed"
            exploration.completed_at = datetime.now(timezone.utc)
            self._store.save_exploration(project_name, exploration)
            if findings:
                self._store.save_findings(project_name, exploration.id, findings)

            await _progress("complete")
            return exploration

        except Exception as exc:
            exploration.status = "failed"
            exploration.completed_at = datetime.now(timezone.utc)
            self._store.save_exploration(project_name, exploration)
            await _progress(f"error: {exc}")
            raise


def _build_title(content: dict, hint: str) -> str:
    """Build a human-readable title from content dict using the hint template."""
    try:
        title = hint.format(**content)
        # Clean up unfilled placeholders
        if "{" in title:
            # Fallback: use first non-None string value
            for v in content.values():
                if isinstance(v, str) and v:
                    return v
            return str(content)
        return title
    except (KeyError, IndexError, TypeError):
        for v in content.values():
            if isinstance(v, str) and v:
                return v
        return str(content)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_exploration_engine.py -v`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/engine/ backend/tests/test_exploration_engine.py
git commit -m "feat: add ExplorationEngine — prompt-to-findings pipeline"
```

---

### Task 7: FastAPI Routers

**Files:**
- Create: `backend/app/routers/projects.py`
- Create: `backend/app/routers/explorations.py`
- Create: `backend/app/routers/findings.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_api.py`

- [ ] **Step 1: Write failing tests for API endpoints**

```python
# backend/tests/test_api.py
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store.project_store import ProjectStore
from app.models import Exploration, Finding


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    """Override the global store with a temp directory for all tests."""
    store = ProjectStore(base_dir=tmp_path)
    monkeypatch.setattr("app.routers.projects.get_store", lambda: store)
    monkeypatch.setattr("app.routers.explorations.get_store", lambda: store)
    monkeypatch.setattr("app.routers.findings.get_store", lambda: store)
    return store


@pytest.fixture
def client():
    return TestClient(app)


class TestProjectEndpoints:
    def test_create_project(self, client):
        resp = client.post("/projects", json={"name": "test-proj", "description": "A test"})
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "test-proj"
        assert data["description"] == "A test"
        assert "id" in data

    def test_create_duplicate_project(self, client):
        client.post("/projects", json={"name": "test-proj"})
        resp = client.post("/projects", json={"name": "test-proj"})
        assert resp.status_code == 409

    def test_list_projects_empty(self, client):
        resp = client.get("/projects")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_projects(self, client):
        client.post("/projects", json={"name": "alpha"})
        client.post("/projects", json={"name": "beta"})
        resp = client.get("/projects")
        assert resp.status_code == 200
        names = [p["name"] for p in resp.json()]
        assert "alpha" in names
        assert "beta" in names

    def test_get_project(self, client):
        client.post("/projects", json={"name": "test-proj", "description": "Hello"})
        resp = client.get("/projects/test-proj")
        assert resp.status_code == 200
        assert resp.json()["description"] == "Hello"

    def test_get_project_not_found(self, client):
        resp = client.get("/projects/nope")
        assert resp.status_code == 404


class TestFindingsEndpoints:
    def _seed_project_with_findings(self, client, tmp_store):
        client.post("/projects", json={"name": "proj"})
        exp = Exploration(project_id="proj", prompt="test")
        tmp_store.save_exploration("proj", exp)
        findings = [
            Finding(
                exploration_id=exp.id,
                project_id="proj",
                category="funding_round",
                title="Series A",
                content={"amount": 10_000_000},
                confidence=0.8,
                extraction_model="test",
            ),
            Finding(
                exploration_id=exp.id,
                project_id="proj",
                category="news",
                title="Launch",
                content={"headline": "Launched"},
                confidence=0.7,
                extraction_model="test",
                tags=["important"],
            ),
        ]
        tmp_store.save_findings("proj", exp.id, findings)
        return findings

    def test_list_findings(self, client, tmp_store):
        self._seed_project_with_findings(client, tmp_store)
        resp = client.get("/projects/proj/findings")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_filter_findings_by_category(self, client, tmp_store):
        self._seed_project_with_findings(client, tmp_store)
        resp = client.get("/projects/proj/findings?category=funding_round")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_filter_findings_by_query(self, client, tmp_store):
        self._seed_project_with_findings(client, tmp_store)
        resp = client.get("/projects/proj/findings?query=Series")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_findings_project_not_found(self, client):
        resp = client.get("/projects/nope/findings")
        assert resp.status_code == 404


class TestExplorationEndpoints:
    def test_list_explorations_empty(self, client):
        client.post("/projects", json={"name": "proj"})
        resp = client.get("/projects/proj/explorations")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_explorations(self, client, tmp_store):
        client.post("/projects", json={"name": "proj"})
        exp = Exploration(project_id="proj", prompt="test prompt")
        tmp_store.save_exploration("proj", exp)
        resp = client.get("/projects/proj/explorations")
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        assert resp.json()[0]["prompt"] == "test prompt"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_api.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.routers.projects'`

- [ ] **Step 3: Implement projects router**

```python
# backend/app/routers/projects.py
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.store.project_store import ProjectStore

router = APIRouter(prefix="/projects", tags=["projects"])

_store: ProjectStore | None = None


def get_store() -> ProjectStore:
    global _store
    if _store is None:
        _store = ProjectStore()
    return _store


class CreateProjectRequest(BaseModel):
    name: str
    description: str | None = None


@router.post("", status_code=201)
def create_project(req: CreateProjectRequest):
    try:
        project = get_store().create_project(req.name, req.description)
        return project.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("")
def list_projects():
    return [p.model_dump() for p in get_store().list_projects()]


@router.get("/{name}")
def get_project(name: str):
    try:
        project = get_store().get_project(name)
        return project.model_dump()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{name}' not found")
```

- [ ] **Step 4: Implement explorations router**

```python
# backend/app/routers/explorations.py
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

from app.store.project_store import ProjectStore

router = APIRouter(prefix="/projects/{project_name}", tags=["explorations"])

_store: ProjectStore | None = None


def get_store() -> ProjectStore:
    global _store
    if _store is None:
        _store = ProjectStore()
    return _store


class ExploreRequest(BaseModel):
    prompt: str


@router.post("/explore", status_code=202)
async def explore(project_name: str, req: ExploreRequest, background_tasks: BackgroundTasks):
    store = get_store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")

    from app.engine.exploration import ExplorationEngine

    engine = ExplorationEngine(store=store)

    # Run in background
    async def _run():
        await engine.run(project_name, req.prompt)

    background_tasks.add_task(_run)
    return {"status": "started", "prompt": req.prompt}


@router.get("/explorations")
def list_explorations(project_name: str):
    store = get_store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")
    return [e.model_dump() for e in store.list_explorations(project_name)]


@router.get("/explorations/{exploration_id}")
def get_exploration(project_name: str, exploration_id: str):
    store = get_store()
    try:
        return store.get_exploration(project_name, exploration_id).model_dump()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Exploration not found")
```

- [ ] **Step 5: Implement findings router**

```python
# backend/app/routers/findings.py
from fastapi import APIRouter, HTTPException, Query

from app.store.project_store import ProjectStore

router = APIRouter(prefix="/projects/{project_name}", tags=["findings"])

_store: ProjectStore | None = None


def get_store() -> ProjectStore:
    global _store
    if _store is None:
        _store = ProjectStore()
    return _store


@router.get("/findings")
def list_findings(
    project_name: str,
    category: str | None = Query(None),
    query: str | None = Query(None),
    tags: list[str] | None = Query(None),
):
    store = get_store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")
    findings = store.search_findings(project_name, query=query, category=category, tags=tags)
    return [f.model_dump() for f in findings]


@router.get("/findings/{finding_id}")
def get_finding(project_name: str, finding_id: str):
    store = get_store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")
    all_findings = store.search_findings(project_name)
    for f in all_findings:
        if f.id == finding_id:
            return f.model_dump()
    raise HTTPException(status_code=404, detail="Finding not found")
```

- [ ] **Step 6: Update main.py to wire up new routers**

Replace the full contents of `backend/app/main.py` with:

```python
# backend/app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import projects, explorations, findings

app = FastAPI(title="Delapan", version="0.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(explorations.router)
app.include_router(findings.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_api.py -v`
Expected: All 11 tests PASS

- [ ] **Step 8: Commit**

```bash
git add backend/app/routers/projects.py backend/app/routers/explorations.py backend/app/routers/findings.py backend/app/main.py backend/tests/test_api.py
git commit -m "feat: add FastAPI routers for projects, explorations, and findings"
```

---

### Task 8: CLI

**Files:**
- Create: `backend/app/cli/__init__.py`
- Create: `backend/app/cli/main.py`
- Test: `backend/tests/test_cli.py`

- [ ] **Step 1: Write failing tests for CLI**

```python
# backend/tests/test_cli.py
from pathlib import Path

import pytest
from typer.testing import CliRunner

from app.cli.main import app


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    """Point CLI to temp dir for all tests."""
    monkeypatch.setenv("STORE_BASE_DIR", str(tmp_path))
    # Also patch the settings so ProjectStore uses tmp_path
    monkeypatch.setattr("app.cli.main._get_store_dir", lambda: tmp_path)
    return tmp_path


@pytest.fixture
def runner():
    return CliRunner()


class TestProjectCommands:
    def test_project_create(self, runner):
        result = runner.invoke(app, ["project", "create", "my-proj", "--description", "Test"])
        assert result.exit_code == 0
        assert "my-proj" in result.output

    def test_project_create_duplicate(self, runner):
        runner.invoke(app, ["project", "create", "my-proj"])
        result = runner.invoke(app, ["project", "create", "my-proj"])
        assert result.exit_code != 0 or "already exists" in result.output

    def test_project_list_empty(self, runner):
        result = runner.invoke(app, ["project", "list"])
        assert result.exit_code == 0

    def test_project_list(self, runner):
        runner.invoke(app, ["project", "create", "alpha"])
        runner.invoke(app, ["project", "create", "beta"])
        result = runner.invoke(app, ["project", "list"])
        assert result.exit_code == 0
        assert "alpha" in result.output
        assert "beta" in result.output


class TestFindingsCommands:
    def test_findings_empty_project(self, runner):
        runner.invoke(app, ["project", "create", "proj"])
        result = runner.invoke(app, ["findings", "proj"])
        assert result.exit_code == 0

    def test_findings_project_not_found(self, runner):
        result = runner.invoke(app, ["findings", "nope"])
        assert result.exit_code != 0 or "not found" in result.output.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_cli.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.cli'`

- [ ] **Step 3: Implement CLI**

```python
# backend/app/cli/__init__.py
```

```python
# backend/app/cli/main.py
from pathlib import Path
from typing import Optional

import typer

from app.store.project_store import ProjectStore
from app.config import settings

app = typer.Typer(name="delapan", help="Project-scoped knowledge base")
project_app = typer.Typer(help="Manage projects")
exploration_app = typer.Typer(help="Manage explorations")
app.add_typer(project_app, name="project")
app.add_typer(exploration_app, name="exploration")


def _get_store_dir() -> Path:
    return Path(settings.store_base_dir)


def _store() -> ProjectStore:
    return ProjectStore(base_dir=_get_store_dir())


# --- Project commands ---


@project_app.command("create")
def project_create(
    name: str,
    description: Optional[str] = typer.Option(None, "--description", "-d"),
):
    """Create a new project."""
    store = _store()
    try:
        project = store.create_project(name, description)
        typer.echo(f"Created project: {project.name} (id={project.id})")
    except ValueError as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=1)


@project_app.command("list")
def project_list():
    """List all projects."""
    store = _store()
    projects = store.list_projects()
    if not projects:
        typer.echo("No projects found.")
        return
    for p in projects:
        desc = f" - {p.description}" if p.description else ""
        typer.echo(f"  {p.name}{desc}")


# --- Exploration commands ---


@exploration_app.command("list")
def exploration_list(project_name: str):
    """List explorations for a project."""
    store = _store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        typer.echo(f"Error: Project '{project_name}' not found", err=True)
        raise typer.Exit(code=1)
    explorations = store.list_explorations(project_name)
    if not explorations:
        typer.echo("No explorations yet.")
        return
    for e in explorations:
        typer.echo(f"  [{e.id}] {e.prompt} ({e.status}, {e.finding_count} findings)")


@exploration_app.command("show")
def exploration_show(project_name: str, exploration_id: str):
    """Show details of an exploration."""
    store = _store()
    try:
        exp = store.get_exploration(project_name, exploration_id)
    except FileNotFoundError:
        typer.echo("Error: Exploration not found", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Exploration: {exp.id}")
    typer.echo(f"Prompt: {exp.prompt}")
    typer.echo(f"Status: {exp.status}")
    typer.echo(f"Findings: {exp.finding_count}")
    if exp.sources:
        typer.echo(f"Sources ({len(exp.sources)}):")
        for s in exp.sources:
            crawled = " [crawled]" if s.was_crawled else ""
            typer.echo(f"  - {s.url}{crawled}")


# --- Explore command (top-level) ---


@app.command("explore")
def explore(
    project_name: str,
    prompt: str,
):
    """Run an exploration against a project's knowledge base."""
    import asyncio

    store = _store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        typer.echo(f"Error: Project '{project_name}' not found", err=True)
        raise typer.Exit(code=1)

    from app.engine.exploration import ExplorationEngine

    engine = ExplorationEngine(store=store)

    async def _run():
        async def _progress(status: str):
            typer.echo(f"  [{status}]")

        return await engine.run(project_name, prompt, on_progress=_progress)

    typer.echo(f"Exploring: {prompt}")
    exploration = asyncio.run(_run())
    typer.echo(f"Done! {exploration.finding_count} findings saved. (id={exploration.id})")


# --- Findings command (top-level) ---


@app.command("findings")
def findings_cmd(
    project_name: str,
    category: Optional[str] = typer.Option(None, "--category", "-c"),
    query: Optional[str] = typer.Option(None, "--query", "-q"),
):
    """Query the knowledge base for a project."""
    store = _store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        typer.echo(f"Error: Project '{project_name}' not found", err=True)
        raise typer.Exit(code=1)

    results = store.search_findings(project_name, query=query, category=category)
    if not results:
        typer.echo("No findings found.")
        return
    for f in results:
        tags = f" [{', '.join(f.tags)}]" if f.tags else ""
        typer.echo(f"  [{f.category}] {f.title} (confidence={f.confidence:.1f}){tags}")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_cli.py -v`
Expected: All 6 tests PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/cli/ backend/tests/test_cli.py
git commit -m "feat: add typer CLI for projects, explorations, and findings"
```

---

### Task 9: Clean Up — Remove DD-Specific Code

**Files:**
- Delete: `backend/app/facets/` (entire directory)
- Delete: `backend/app/services/orchestrator.py`
- Delete: `backend/app/services/company_orchestrator.py`
- Delete: `backend/app/routers/investigate.py`
- Delete: `backend/app/models.py` (SQLAlchemy models)
- Delete: `backend/app/db.py`
- Delete: `backend/app/schemas/findings.py` (DD-specific extraction schemas)
- Delete: `backend/app/templates/` (report templates)
- Delete: `backend/alembic/` (migration directory)
- Delete: `backend/alembic.ini`
- Delete: `docker-compose.yml` (PostgreSQL)
- Modify: `backend/app/routers/__init__.py` (if exists, clean imports)
- Test: run full test suite

- [ ] **Step 1: Delete DD-specific files**

```bash
rm -rf backend/app/facets/
rm -f backend/app/services/orchestrator.py
rm -f backend/app/services/company_orchestrator.py
rm -f backend/app/routers/investigate.py
rm -f backend/app/models.py
rm -f backend/app/db.py
rm -f backend/app/schemas/findings.py
rm -rf backend/app/templates/
rm -rf backend/alembic/
rm -f backend/alembic.ini
rm -f docker-compose.yml
```

- [ ] **Step 2: Clean up any remaining `__init__.py` files that import deleted modules**

Check `backend/app/routers/__init__.py` and `backend/app/schemas/__init__.py` — if they import deleted modules, clean them up. If `backend/app/schemas/` is empty after removing `findings.py`, delete the directory:

```bash
# If schemas dir is empty or only has __init__.py:
rm -rf backend/app/schemas/
```

- [ ] **Step 3: Run full test suite to verify nothing is broken**

Run: `cd backend && python -m pytest -v`
Expected: All tests from tasks 1-8 PASS. Any old tests referencing deleted code should also be removed.

- [ ] **Step 4: Remove old tests that reference deleted code**

```bash
# Remove any test files that test the old DD-specific code
rm -f backend/tests/test_investigation.py
rm -f backend/tests/test_facets.py
rm -f backend/tests/test_orchestrator.py
rm -f backend/tests/test_e2e*.py
```

- [ ] **Step 5: Run tests again to confirm clean suite**

Run: `cd backend && python -m pytest -v`
Expected: All remaining tests PASS — only test_models, test_store, test_planner, test_services_adapted, test_exploration_engine, test_api, test_cli

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "chore: remove DD-specific code (facets, orchestrators, SQLAlchemy, templates)"
```

---

### Task 10: Update CLAUDE.md

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Update CLAUDE.md to reflect new architecture**

Replace the full contents of `CLAUDE.md` with:

```markdown
# CLAUDE.md

This file provides guidance to Claude Code when working with this repository.

## What is this

General-purpose, project-scoped knowledge base. Users create projects, run free-form explorations (web search + crawl + LLM extraction), and accumulate structured findings with source provenance over time. JSON flat-file persistence under `~/.delapan/<project>/`.

## Commands

### Backend
```bash
# Install backend
pip install -e ".[dev]"

# Run API server
cd backend && python -m uvicorn app.main:app --reload

# Run all tests
cd backend && python -m pytest -v

# CLI
delapan project create "my-project"
delapan explore "my-project" "What funding has Anduril raised?"
delapan findings "my-project"
```

## Architecture

### Pipeline Flow
1. User provides a free-form prompt
2. LLM Query Planner generates search queries + extraction instructions
3. Search (Tavily) runs queries, deduplicates by URL
4. Crawl (Crawl4AI) fetches top pages concurrently
5. Extract (Instructor + Claude) extracts structured findings per page
6. Merge (fuzzy dedup) consolidates similar findings
7. Persist to JSON flat files under `~/.delapan/<project>/`

### Key Files
- `backend/app/models/` -- Pydantic models: Project, Exploration, Source, Finding
- `backend/app/services/` -- search (Tavily), crawler (Crawl4AI), extractor (Instructor), planner (LLM), merger
- `backend/app/engine/exploration.py` -- ExplorationEngine (orchestrates pipeline)
- `backend/app/store/project_store.py` -- JSON flat-file persistence
- `backend/app/routers/` -- FastAPI endpoints: projects, explorations, findings
- `backend/app/cli/main.py` -- typer CLI

### Storage
```
~/.delapan/<project-name>/
  project.json
  explorations/<date>-<id>.json
  findings/<exploration-id>/finding-001.json
```

### Environment
- Requires `.env` with `ANTHROPIC_API_KEY`, `TAVILY_API_KEY`
- Python 3.11+
```

- [ ] **Step 2: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: update CLAUDE.md for knowledge base architecture"
```
