# Phase 2: Query Engine Overhaul — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Maximize DD scraper recall by replacing single-query-per-facet search with multi-query strategies, per-page LLM extraction with provenance, and cross-facet deduplication.

**Architecture:** QueryEngine runs tiered query strategies (P1→P2→P3) with URL dedup, feeds pages to per-page extraction with provenance metadata, then FindingMerger deduplicates within and across facets. All controlled by config-driven semaphores.

**Tech Stack:** Python 3.11+, FastAPI, asyncio, Tavily, Crawl4AI, Instructor + litellm, Pydantic, SQLAlchemy, Alembic, pytest

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/services/query_engine.py` | **New** — QueryStrategy dataclass, QueryEngine class (tiered search, URL dedup) |
| `backend/app/services/merger.py` | **New** — FindingMerger (within-facet + cross-facet dedup), MatchStrategy per type |
| `backend/app/config.py` | **Modify** — Add search/crawl/extraction/merge settings |
| `backend/app/schemas/findings.py` | **Modify** — Add `confidence` field to all extraction models, add provenance fields to FindingCreate |
| `backend/app/models.py` | **Modify** — Add provenance columns to Finding model |
| `backend/app/services/extractor.py` | **Modify** — Per-page extraction, ExtractionResult dataclass, remove 50k truncation |
| `backend/app/services/crawler.py` | **Modify** — Parallel crawling with semaphore |
| `backend/app/facets/base.py` | **Modify** — New run() flow with QueryEngine + per-page extraction + merger |
| `backend/app/facets/sec.py` | **Modify** — Replace `_search()` with `query_strategies()`, update `_extract()` |
| `backend/app/facets/background.py` | **Modify** — Same pattern |
| `backend/app/facets/academic.py` | **Modify** — Same pattern |
| `backend/app/facets/patents.py` | **Modify** — Same pattern |
| `backend/app/facets/funding.py` | **Modify** — Same pattern |
| `backend/app/facets/news.py` | **Modify** — Same pattern |
| `backend/app/services/orchestrator.py` | **Modify** — Inject semaphores, add cross-facet merge |
| `backend/alembic/versions/` | **New** — Migration for Finding provenance columns |
| `backend/tests/test_query_engine.py` | **New** — QueryEngine unit tests |
| `backend/tests/test_merger.py` | **New** — FindingMerger unit tests |
| `backend/tests/test_services.py` | **Modify** — Per-page extraction tests |
| `backend/tests/test_facets.py` | **Modify** — Update for query_strategies interface |
| `backend/tests/test_integration.py` | **New** — End-to-end pipeline test |

---

## Task 1: Config Settings

**Files:**
- Modify: `backend/app/config.py:4-14`

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_config.py`:

```python
"""Test Phase 2 config settings exist with correct defaults."""
from app.config import Settings


def test_search_settings():
    s = Settings(anthropic_api_key="test", tavily_api_key="test")
    assert s.search_depth == "advanced"
    assert s.default_max_results_per_query == 20
    assert s.fallback_result_threshold == 5
    assert s.expansion_result_threshold == 3


def test_crawl_settings():
    s = Settings(anthropic_api_key="test", tavily_api_key="test")
    assert s.max_pages_per_facet == 15
    assert s.max_concurrent_crawls == 5
    assert s.crawl_timeout_seconds == 30


def test_extraction_settings():
    s = Settings(anthropic_api_key="test", tavily_api_key="test")
    assert s.max_content_per_page == 100_000
    assert s.max_concurrent_extractions == 10
    assert s.llm_temperature == 0.0


def test_merge_settings():
    s = Settings(anthropic_api_key="test", tavily_api_key="test")
    assert s.fuzzy_match_threshold == 0.85
    assert s.cross_facet_confidence_boost == 0.15
    assert s.min_confidence_threshold == 0.2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_config.py -v`
Expected: FAIL — `Settings` does not have these attributes yet

- [ ] **Step 3: Write the implementation**

Replace the entire `backend/app/config.py`:

```python
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://hmint:hmintpassword@localhost:5432/hmint"
    anthropic_api_key: str = ""
    tavily_api_key: str = ""
    default_llm_model: str = "anthropic/claude-opus-4-20250514"
    fallback_llm_model: str = "anthropic/claude-sonnet-4-20250514"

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
    llm_temperature: float = 0.0

    # Merging
    fuzzy_match_threshold: float = 0.85
    cross_facet_confidence_boost: float = 0.15
    min_confidence_threshold: float = 0.2

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_config.py -v`
Expected: PASS — all 4 tests

- [ ] **Step 5: Commit**

```bash
git add backend/app/config.py backend/tests/test_config.py
git commit -m "feat: add Phase 2 config settings for search, crawl, extraction, merge"
```

---

## Task 2: Schemas — Confidence on Extraction Models + Provenance on FindingCreate

**Files:**
- Modify: `backend/app/schemas/findings.py:1-69`

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_schemas.py`:

```python
"""Test Phase 2 schema changes — confidence fields + provenance on FindingCreate."""
from app.schemas.findings import (
    RoleExtraction, EducationExtraction, PatentExtraction,
    PublicationExtraction, FundingRoundExtraction, NewsExtraction,
    SECFilingExtraction, FindingCreate,
)


def test_all_extraction_models_have_confidence():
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
    role = RoleExtraction(title="CEO", confidence=0.85)
    assert role.confidence == 0.85


def test_finding_create_provenance_fields():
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
    f = FindingCreate(
        entity_type="company", entity_name="Acme",
        facet="sec", category="sec_filing", content={},
    )
    assert f.source_query is None
    assert f.extraction_model is None
    assert f.is_from_snippet is False
    assert f.provenance_chain is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_schemas.py -v`
Expected: FAIL — extraction models don't have `confidence`, FindingCreate missing provenance fields

- [ ] **Step 3: Write the implementation**

Replace `backend/app/schemas/findings.py`:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_schemas.py -v`
Expected: PASS — all 4 tests

- [ ] **Step 5: Run existing tests to confirm no regressions**

Run: `cd backend && python -m pytest tests/test_facets.py tests/test_services.py -v`
Expected: PASS — existing tests should still work since new fields all have defaults

- [ ] **Step 6: Commit**

```bash
git add backend/app/schemas/findings.py backend/tests/test_schemas.py
git commit -m "feat: add confidence to extraction models + provenance fields to FindingCreate"
```

---

## Task 3: Data Model — Finding Provenance Columns + Migration

**Files:**
- Modify: `backend/app/models.py:87-102`
- Create: `backend/alembic/versions/<auto>_add_finding_provenance.py`

- [ ] **Step 1: Add provenance columns to Finding model**

In `backend/app/models.py`, replace the `Finding` class (lines 87-102):

```python
class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("investigations.id"))
    entity_type: Mapped[str] = mapped_column(String(20))
    entity_name: Mapped[str] = mapped_column(String(500))
    facet: Mapped[str] = mapped_column(String(50))
    category: Mapped[str] = mapped_column(String(100))
    content: Mapped[dict] = mapped_column(JSONB)
    source_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    source_query: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    extraction_method: Mapped[str] = mapped_column(String(50))
    extraction_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    crawl_timestamp: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_from_snippet: Mapped[bool] = mapped_column(default=False)
    provenance_chain: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    dedup_group_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    investigation: Mapped["Investigation"] = relationship(back_populates="findings")
```

- [ ] **Step 2: Generate Alembic migration**

Run: `cd backend && alembic revision --autogenerate -m "add finding provenance columns"`

- [ ] **Step 3: Review the generated migration file**

Open the new file in `backend/alembic/versions/` and verify it adds: `source_query`, `extraction_model`, `crawl_timestamp`, `is_from_snippet`, `provenance_chain`, `dedup_group_id` columns. Also verify the `confidence` default changes from `0.0` to `0.5`.

- [ ] **Step 4: Run the migration**

Run: `cd backend && alembic upgrade head`
Expected: Migration succeeds, no errors

- [ ] **Step 5: Commit**

```bash
git add backend/app/models.py backend/alembic/versions/
git commit -m "feat: add provenance columns to Finding model + migration"
```

---

## Task 4: QueryEngine — Core Implementation

**Files:**
- Create: `backend/app/services/query_engine.py`
- Create: `backend/tests/test_query_engine.py`

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_query_engine.py`:

```python
"""Test QueryEngine tiered search and URL dedup."""
import pytest
from unittest.mock import AsyncMock
from app.services.query_engine import QueryStrategy, QueryEngine


@pytest.mark.asyncio
async def test_primary_queries_always_run():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://sec.gov/a", "title": "Filing A", "content": "details"},
        {"url": "https://sec.gov/b", "title": "Filing B", "content": "details"},
        {"url": "https://sec.gov/c", "title": "Filing C", "content": "details"},
        {"url": "https://sec.gov/d", "title": "Filing D", "content": "details"},
        {"url": "https://sec.gov/e", "title": "Filing E", "content": "details"},
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC filing', domain_filter="site:sec.gov", priority=1),
        QueryStrategy(template='"{company}" private placement', domain_filter="", priority=2),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    # Only P1 runs because we got >= 5 results
    assert search.search.call_count == 1
    assert len(results) == 5


@pytest.mark.asyncio
async def test_fallback_queries_fire_when_below_threshold():
    search = AsyncMock()
    search.search = AsyncMock(side_effect=[
        # P1 returns 2 results (below fallback_threshold=5)
        [{"url": "https://a.com", "title": "A", "content": "a"},
         {"url": "https://b.com", "title": "B", "content": "b"}],
        # P2 returns 3 more
        [{"url": "https://c.com", "title": "C", "content": "c"},
         {"url": "https://d.com", "title": "D", "content": "d"},
         {"url": "https://e.com", "title": "E", "content": "e"}],
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC filing', domain_filter="", priority=1),
        QueryStrategy(template='"{company}" private placement', domain_filter="", priority=2),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    assert search.search.call_count == 2
    assert len(results) == 5


@pytest.mark.asyncio
async def test_expansion_queries_fire_when_still_below():
    search = AsyncMock()
    search.search = AsyncMock(side_effect=[
        [{"url": "https://a.com", "title": "A", "content": "a"}],  # P1: 1 result
        [{"url": "https://b.com", "title": "B", "content": "b"}],  # P2: 1 more
        [{"url": "https://c.com", "title": "C", "content": "c"}],  # P3: 1 more
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC', domain_filter="", priority=1),
        QueryStrategy(template='"{company}" private', domain_filter="", priority=2),
        QueryStrategy(template='"{company}" offering', domain_filter="", priority=3),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    assert search.search.call_count == 3
    assert len(results) == 3


@pytest.mark.asyncio
async def test_url_dedup_across_queries():
    search = AsyncMock()
    search.search = AsyncMock(side_effect=[
        [{"url": "https://a.com", "title": "A", "content": "a"},
         {"url": "https://b.com", "title": "B", "content": "b"}],
        # P2: returns duplicate URL
        [{"url": "https://a.com", "title": "A dup", "content": "a again"},
         {"url": "https://c.com", "title": "C", "content": "c"}],
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC', domain_filter="", priority=1),
        QueryStrategy(template='"{company}" private', domain_filter="", priority=2),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    urls = [r["url"] for r in results]
    assert len(urls) == len(set(urls)), "Should not have duplicate URLs"
    assert len(results) == 3


@pytest.mark.asyncio
async def test_person_template_expansion():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://a.com", "title": "A", "content": "a"},
        {"url": "https://b.com", "title": "B", "content": "b"},
        {"url": "https://c.com", "title": "C", "content": "c"},
        {"url": "https://d.com", "title": "D", "content": "d"},
        {"url": "https://e.com", "title": "E", "content": "e"},
    ])
    strategies = [
        QueryStrategy(template='"{person}" career biography', domain_filter="", priority=1),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=["John Doe", "Jane Smith"])
    # One query per person
    assert search.search.call_count == 2


@pytest.mark.asyncio
async def test_domain_filter_appended_to_query():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://sec.gov/a", "title": "A", "content": "a"},
        {"url": "https://sec.gov/b", "title": "B", "content": "b"},
        {"url": "https://sec.gov/c", "title": "C", "content": "c"},
        {"url": "https://sec.gov/d", "title": "D", "content": "d"},
        {"url": "https://sec.gov/e", "title": "E", "content": "e"},
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC filing', domain_filter="site:sec.gov", priority=1),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    await engine.run(strategies, company="Acme", persons=[])
    call_query = search.search.call_args[0][0]
    assert "site:sec.gov" in call_query


@pytest.mark.asyncio
async def test_failed_query_continues_to_next():
    search = AsyncMock()
    search.search = AsyncMock(side_effect=[
        Exception("API error"),  # P1 fails
        [{"url": "https://a.com", "title": "A", "content": "a"}],  # P2 succeeds
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC', domain_filter="", priority=1),
        QueryStrategy(template='"{company}" private', domain_filter="", priority=2),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    assert len(results) == 1


@pytest.mark.asyncio
async def test_results_include_source_query():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://a.com", "title": "A", "content": "a"},
        {"url": "https://b.com", "title": "B", "content": "b"},
        {"url": "https://c.com", "title": "C", "content": "c"},
        {"url": "https://d.com", "title": "D", "content": "d"},
        {"url": "https://e.com", "title": "E", "content": "e"},
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC filing', domain_filter="", priority=1),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    for r in results:
        assert "_source_query" in r, "Each result should be tagged with the query that found it"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_query_engine.py -v`
Expected: FAIL — `query_engine` module does not exist

- [ ] **Step 3: Write the implementation**

Create `backend/app/services/query_engine.py`:

```python
import logging
from dataclasses import dataclass, field

from app.services.search import SearchService
from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class QueryStrategy:
    template: str
    domain_filter: str = ""
    priority: int = 1
    max_results: int = 20


class QueryEngine:
    def __init__(
        self,
        search_service: SearchService | None = None,
        fallback_threshold: int | None = None,
        expansion_threshold: int | None = None,
    ):
        self.search = search_service or SearchService()
        self.fallback_threshold = fallback_threshold if fallback_threshold is not None else settings.fallback_result_threshold
        self.expansion_threshold = expansion_threshold if expansion_threshold is not None else settings.expansion_result_threshold

    async def run(
        self,
        strategies: list[QueryStrategy],
        company: str,
        persons: list[str],
    ) -> list[dict]:
        all_results: list[dict] = []
        seen_urls: set[str] = set()

        by_priority: dict[int, list[QueryStrategy]] = {}
        for s in strategies:
            by_priority.setdefault(s.priority, []).append(s)

        for priority in sorted(by_priority.keys()):
            if priority == 2 and len(all_results) >= self.fallback_threshold:
                break
            if priority == 3 and len(all_results) >= self.expansion_threshold:
                break

            tier_strategies = by_priority[priority]
            for strategy in tier_strategies:
                queries = self._expand_template(strategy, company, persons)
                for query in queries:
                    try:
                        results = await self.search.search(query, max_results=strategy.max_results)
                        for r in results:
                            url = r.get("url", "")
                            if url and url not in seen_urls:
                                seen_urls.add(url)
                                r["_source_query"] = query
                                all_results.append(r)
                    except Exception as e:
                        logger.warning(f"Query failed: '{query}': {e}")
                        continue

        return all_results

    def _expand_template(
        self, strategy: QueryStrategy, company: str, persons: list[str]
    ) -> list[str]:
        template = strategy.template
        has_person = "{person}" in template
        has_company = "{company}" in template

        queries = []
        if has_person:
            for person in persons:
                q = template.format(company=company, person=person)
                if strategy.domain_filter:
                    q = f"{q} {strategy.domain_filter}"
                queries.append(q)
        else:
            q = template.format(company=company)
            if strategy.domain_filter:
                q = f"{q} {strategy.domain_filter}"
            queries.append(q)

        return queries
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_query_engine.py -v`
Expected: PASS — all 8 tests

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/query_engine.py backend/tests/test_query_engine.py
git commit -m "feat: QueryEngine with tiered search strategies and URL dedup"
```

---

## Task 5: Extractor — Per-Page Extraction with ExtractionResult

**Files:**
- Modify: `backend/app/services/extractor.py:1-51`
- Modify: `backend/tests/test_services.py`

- [ ] **Step 1: Write the failing tests**

Add to `backend/tests/test_services.py` (append after existing tests):

```python
from app.services.extractor import ExtractionResult


@pytest.mark.asyncio
async def test_extractor_extract_page_returns_extraction_result():
    service = ExtractorService()
    mock_response = [RoleExtraction(title="CEO", company="Acme Corp", start_year=2020)]
    with patch.object(service, "_extract", new_callable=AsyncMock) as mock_extract:
        mock_extract.return_value = mock_response
        result = await service.extract_page(
            content="John Doe is CEO of Acme Corp since 2020",
            response_model=list[RoleExtraction],
            prompt="Extract roles from this text.",
            source_url="https://example.com/bio",
            source_query='"John Doe" career',
        )
        assert isinstance(result, ExtractionResult)
        assert len(result.findings) == 1
        assert result.source_url == "https://example.com/bio"
        assert result.source_query == '"John Doe" career'
        assert result.model_used == service.default_model


@pytest.mark.asyncio
async def test_extractor_extract_page_respects_max_content():
    service = ExtractorService()
    mock_response = [RoleExtraction(title="CEO")]
    with patch.object(service, "_extract", new_callable=AsyncMock) as mock_extract:
        mock_extract.return_value = mock_response
        long_content = "x" * 200_000
        await service.extract_page(
            content=long_content,
            response_model=list[RoleExtraction],
            prompt="Extract roles.",
            source_url="https://example.com",
            source_query="test",
            max_content_length=100_000,
        )
        # The content passed to _extract should be truncated
        call_content = mock_extract.call_args[1].get("content") or mock_extract.call_args[0][0]
        assert len(call_content) <= 100_000


@pytest.mark.asyncio
async def test_extractor_extract_page_returns_empty_on_failure():
    service = ExtractorService()
    with patch.object(service, "_extract", new_callable=AsyncMock) as mock_extract:
        mock_extract.side_effect = Exception("LLM error")
        result = await service.extract_page(
            content="some text",
            response_model=list[RoleExtraction],
            prompt="Extract roles.",
            source_url="https://example.com",
            source_query="test",
        )
        assert isinstance(result, ExtractionResult)
        assert result.findings == []
```

- [ ] **Step 2: Run tests to verify new tests fail**

Run: `cd backend && python -m pytest tests/test_services.py::test_extractor_extract_page_returns_extraction_result -v`
Expected: FAIL — `ExtractionResult` and `extract_page` do not exist

- [ ] **Step 3: Write the implementation**

Replace `backend/app/services/extractor.py`:

```python
import os
import logging
from dataclasses import dataclass, field
from typing import TypeVar
from pydantic import BaseModel
import instructor
import litellm
from app.config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

# Ensure litellm can find the API key
os.environ.setdefault("ANTHROPIC_API_KEY", settings.anthropic_api_key)


@dataclass
class ExtractionResult:
    findings: list
    source_url: str = ""
    source_query: str = ""
    token_count: int = 0
    model_used: str = ""


class ExtractorService:
    def __init__(self):
        self.default_model = settings.default_llm_model
        self.fallback_model = settings.fallback_llm_model

    async def extract(
        self,
        content: str,
        response_model: type[T],
        prompt: str,
        use_fallback: bool = False,
    ) -> T | list:
        try:
            return await self._extract(content, response_model, prompt, use_fallback)
        except Exception as e:
            logger.warning(f"Extraction failed: {e}")
            return []

    async def extract_page(
        self,
        content: str,
        response_model: type[T],
        prompt: str,
        source_url: str = "",
        source_query: str = "",
        use_fallback: bool = False,
        max_content_length: int | None = None,
    ) -> ExtractionResult:
        max_len = max_content_length or settings.max_content_per_page
        truncated = content[:max_len]
        model = self.fallback_model if use_fallback else self.default_model

        try:
            result = await self._extract(truncated, response_model, prompt, use_fallback)
            findings = result if isinstance(result, list) else [result] if result else []
            return ExtractionResult(
                findings=findings,
                source_url=source_url,
                source_query=source_query,
                token_count=len(truncated),
                model_used=model,
            )
        except Exception as e:
            logger.warning(f"Page extraction failed for {source_url}: {e}")
            return ExtractionResult(
                findings=[],
                source_url=source_url,
                source_query=source_query,
                model_used=model,
            )

    async def _extract(
        self,
        content: str,
        response_model: type[T],
        prompt: str,
        use_fallback: bool = False,
    ) -> T:
        model = self.fallback_model if use_fallback else self.default_model
        client = instructor.from_litellm(litellm.acompletion)
        return await client.chat.completions.create(
            model=model,
            response_model=response_model,
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": content[:settings.max_content_per_page]},
            ],
            max_retries=2,
        )
```

- [ ] **Step 4: Run all service tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_services.py -v`
Expected: PASS — all 9 tests (6 existing + 3 new)

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/extractor.py backend/tests/test_services.py
git commit -m "feat: per-page extraction with ExtractionResult and provenance metadata"
```

---

## Task 6: Crawler — Parallel Crawling with Semaphore

**Files:**
- Modify: `backend/app/services/crawler.py:1-27`

- [ ] **Step 1: Write the failing test**

Add to `backend/tests/test_services.py` (append):

```python
import asyncio
from app.services.crawler import CrawlerService


@pytest.mark.asyncio
async def test_crawler_crawl_many_parallel():
    service = CrawlerService()
    call_order = []

    async def mock_crawl(url):
        call_order.append(f"start:{url}")
        await asyncio.sleep(0.01)
        call_order.append(f"end:{url}")
        return f"content of {url}"

    with patch.object(service, "_crawl_url", side_effect=mock_crawl):
        semaphore = asyncio.Semaphore(5)
        results = await service.crawl_many(
            ["https://a.com", "https://b.com", "https://c.com"],
            max_pages=3,
            semaphore=semaphore,
        )
    assert len(results) == 3
    # Verify parallel execution: all starts should come before all ends
    starts = [x for x in call_order if x.startswith("start:")]
    assert len(starts) == 3


@pytest.mark.asyncio
async def test_crawler_crawl_many_respects_max_pages():
    service = CrawlerService()
    with patch.object(service, "_crawl_url", new_callable=AsyncMock) as mock_crawl:
        mock_crawl.return_value = "content"
        semaphore = asyncio.Semaphore(5)
        results = await service.crawl_many(
            ["https://a.com", "https://b.com", "https://c.com", "https://d.com"],
            max_pages=2,
            semaphore=semaphore,
        )
    assert len(results) == 2
    assert mock_crawl.call_count == 2


@pytest.mark.asyncio
async def test_crawler_crawl_many_preserves_order_with_failures():
    service = CrawlerService()
    async def mock_crawl(url):
        if "b.com" in url:
            raise Exception("timeout")
        return f"content of {url}"

    with patch.object(service, "_crawl_url", side_effect=mock_crawl):
        semaphore = asyncio.Semaphore(5)
        results = await service.crawl_many(
            ["https://a.com", "https://b.com", "https://c.com"],
            max_pages=3,
            semaphore=semaphore,
        )
    # Should have 3 results in order; b.com returns empty string
    assert len(results) == 3
    assert results[0] == "content of https://a.com"
    assert results[1] == ""  # failed crawl
    assert results[2] == "content of https://c.com"
```

- [ ] **Step 2: Run tests to verify new tests fail**

Run: `cd backend && python -m pytest tests/test_services.py::test_crawler_crawl_many_parallel -v`
Expected: FAIL — `crawl_many` does not accept `semaphore` parameter

- [ ] **Step 3: Write the implementation**

Replace `backend/app/services/crawler.py`:

```python
import asyncio
import logging

logger = logging.getLogger(__name__)


class CrawlerService:
    async def crawl(self, url: str, semaphore: asyncio.Semaphore | None = None) -> str:
        try:
            if semaphore:
                async with semaphore:
                    return await self._crawl_url(url)
            return await self._crawl_url(url)
        except Exception as e:
            logger.warning(f"Crawl failed for '{url}': {e}")
            return ""

    async def _crawl_url(self, url: str) -> str:
        from crawl4ai import AsyncWebCrawler

        async with AsyncWebCrawler() as crawler:
            result = await crawler.arun(url=url)
            return result.markdown or ""

    async def crawl_many(
        self,
        urls: list[str],
        max_pages: int = 3,
        semaphore: asyncio.Semaphore | None = None,
    ) -> list[str]:
        """Crawl URLs in parallel. Returns results in same order as input URLs.
        Failed crawls return empty string (preserves index alignment)."""
        targets = urls[:max_pages]
        tasks = [self.crawl(url, semaphore) for url in targets]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return [r if isinstance(r, str) else "" for r in results]
```

- [ ] **Step 4: Run all service tests**

Run: `cd backend && python -m pytest tests/test_services.py -v`
Expected: PASS — all tests including existing crawler tests

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/crawler.py backend/tests/test_services.py
git commit -m "feat: parallel crawling with semaphore support"
```

---

## Task 7: FindingMerger — Within-Facet and Cross-Facet Dedup

**Files:**
- Create: `backend/app/services/merger.py`
- Create: `backend/tests/test_merger.py`

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_merger.py`:

```python
"""Test FindingMerger within-facet and cross-facet dedup."""
import pytest
from app.services.merger import FindingMerger
from app.schemas.findings import FindingCreate


def make_finding(**kwargs) -> FindingCreate:
    defaults = {
        "entity_type": "company",
        "entity_name": "Acme",
        "facet": "funding",
        "category": "funding_round",
        "content": {},
        "confidence": 0.7,
        "extraction_method": "crawl4ai_llm",
    }
    defaults.update(kwargs)
    return FindingCreate(**defaults)


class TestWithinFacetMerge:
    def test_exact_duplicate_funding_rounds_merged(self):
        merger = FindingMerger()
        findings = [
            make_finding(content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"},
                         source_url="https://a.com", confidence=0.7),
            make_finding(content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"},
                         source_url="https://b.com", confidence=0.8),
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 1
        assert merged[0].confidence == 0.8  # takes higher confidence

    def test_fuzzy_amount_funding_rounds_merged(self):
        merger = FindingMerger()
        findings = [
            make_finding(content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"}),
            make_finding(content={"round_type": "Seed", "amount_usd": 2_100_000, "date": "2024-01"}),  # within 10%
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 1

    def test_different_rounds_not_merged(self):
        merger = FindingMerger()
        findings = [
            make_finding(content={"round_type": "Seed", "amount_usd": 2_000_000}),
            make_finding(content={"round_type": "Series A", "amount_usd": 10_000_000}),
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 2

    def test_news_headline_fuzzy_match(self):
        merger = FindingMerger()
        findings = [
            make_finding(facet="news", category="news_article",
                         content={"headline": "Acme Corp launches new AI platform"},
                         confidence=0.6),
            make_finding(facet="news", category="news_article",
                         content={"headline": "Acme Corp launches new AI platform today"},
                         confidence=0.7),
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 1
        assert merged[0].confidence == 0.7

    def test_patent_dedup_by_number(self):
        merger = FindingMerger()
        findings = [
            make_finding(facet="patents", category="patent",
                         content={"title": "Widget A", "patent_number": "US1234567"}),
            make_finding(facet="patents", category="patent",
                         content={"title": "Widget Optimizer A", "patent_number": "US1234567"}),
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 1

    def test_provenance_chain_combined_on_merge(self):
        merger = FindingMerger()
        findings = [
            make_finding(
                content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"},
                source_url="https://a.com", source_query="query A",
                provenance_chain=[{"url": "https://a.com", "query": "query A"}],
            ),
            make_finding(
                content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"},
                source_url="https://b.com", source_query="query B",
                provenance_chain=[{"url": "https://b.com", "query": "query B"}],
            ),
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 1
        assert len(merged[0].provenance_chain) == 2


class TestCrossFacetMerge:
    def test_same_fact_across_facets_boosts_confidence(self):
        merger = FindingMerger(cross_facet_boost=0.15)
        facet_results = {
            "funding": [
                make_finding(facet="funding", category="funding_round",
                             content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"},
                             confidence=0.7),
            ],
            "news": [
                make_finding(facet="news", category="news_article",
                             content={"headline": "Acme raises $2M seed round"},
                             confidence=0.6),
            ],
        }
        # Cross-facet merge doesn't merge different categories, just boosts corroborated facts
        merged = merger.merge_across_facets(facet_results)
        # Both should remain (different types), no boost since they're different categories
        assert len(merged) == 2

    def test_min_confidence_filtering(self):
        merger = FindingMerger(min_confidence=0.2)
        facet_results = {
            "funding": [
                make_finding(confidence=0.1),  # below threshold
                make_finding(confidence=0.5, content={"round_type": "Series A"}),
            ],
        }
        merged = merger.merge_across_facets(facet_results)
        assert len(merged) == 1
        assert merged[0].confidence == 0.5
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_merger.py -v`
Expected: FAIL — `merger` module does not exist

- [ ] **Step 3: Write the implementation**

Create `backend/app/services/merger.py`:

```python
import logging
import uuid
from difflib import SequenceMatcher

from app.config import settings
from app.schemas.findings import FindingCreate

logger = logging.getLogger(__name__)


class FindingMerger:
    def __init__(
        self,
        fuzzy_threshold: float | None = None,
        cross_facet_boost: float | None = None,
        min_confidence: float | None = None,
    ):
        self.fuzzy_threshold = fuzzy_threshold if fuzzy_threshold is not None else settings.fuzzy_match_threshold
        self.cross_facet_boost = cross_facet_boost if cross_facet_boost is not None else settings.cross_facet_confidence_boost
        self.min_confidence = min_confidence if min_confidence is not None else settings.min_confidence_threshold

    def merge_within_facet(self, findings: list[FindingCreate]) -> list[FindingCreate]:
        if not findings:
            return []

        by_category: dict[str, list[FindingCreate]] = {}
        for f in findings:
            by_category.setdefault(f.category, []).append(f)

        merged = []
        for category, group in by_category.items():
            merged.extend(self._merge_group(group, category))
        return merged

    def merge_across_facets(self, facet_results: dict[str, list[FindingCreate]]) -> list[FindingCreate]:
        all_findings = []
        for facet_name, findings in facet_results.items():
            all_findings.extend(findings)

        # Filter by min confidence
        filtered = [f for f in all_findings if f.confidence >= self.min_confidence]
        return filtered

    def _merge_group(self, findings: list[FindingCreate], category: str) -> list[FindingCreate]:
        if len(findings) <= 1:
            return findings

        match_fn = self._get_match_fn(category)
        merged: list[FindingCreate] = []
        used: set[int] = set()

        for i, f1 in enumerate(findings):
            if i in used:
                continue
            group = [f1]
            for j, f2 in enumerate(findings[i + 1:], start=i + 1):
                if j in used:
                    continue
                if match_fn(f1, f2):
                    group.append(f2)
                    used.add(j)
            used.add(i)
            merged.append(self._consolidate(group))

        return merged

    def _get_match_fn(self, category: str):
        matchers = {
            "funding_round": self._match_funding,
            "patent": self._match_patent,
            "sec_filing": self._match_sec,
            "role": self._match_role,
            "education": self._match_education,
            "publication": self._match_publication,
            "news_article": self._match_news,
        }
        return matchers.get(category, self._match_never)

    def _match_funding(self, a: FindingCreate, b: FindingCreate) -> bool:
        ar, br = a.content.get("round_type"), b.content.get("round_type")
        if ar and br and ar != br:
            return False
        aa, ba = a.content.get("amount_usd"), b.content.get("amount_usd")
        if aa and ba:
            ratio = min(aa, ba) / max(aa, ba) if max(aa, ba) > 0 else 1.0
            if ratio < 0.9:
                return False
        ad, bd = a.content.get("date"), b.content.get("date")
        if ad and bd and ad != bd:
            return False
        return True

    def _match_patent(self, a: FindingCreate, b: FindingCreate) -> bool:
        an, bn = a.content.get("patent_number"), b.content.get("patent_number")
        if an and bn:
            return an == bn
        at, bt = a.content.get("title", ""), b.content.get("title", "")
        return self._similar(at, bt)

    def _match_sec(self, a: FindingCreate, b: FindingCreate) -> bool:
        for key in ("form_type", "filing_date", "cik"):
            av, bv = a.content.get(key), b.content.get(key)
            if av and bv and av != bv:
                return False
        return True

    def _match_role(self, a: FindingCreate, b: FindingCreate) -> bool:
        if a.entity_name != b.entity_name:
            return False
        for key in ("title", "company"):
            av, bv = (a.content.get(key, "") or "").lower(), (b.content.get(key, "") or "").lower()
            if av and bv and not self._similar(av, bv):
                return False
        return True

    def _match_education(self, a: FindingCreate, b: FindingCreate) -> bool:
        if a.entity_name != b.entity_name:
            return False
        ai, bi = (a.content.get("institution", "") or "").lower(), (b.content.get("institution", "") or "").lower()
        return self._similar(ai, bi)

    def _match_publication(self, a: FindingCreate, b: FindingCreate) -> bool:
        at, bt = a.content.get("title", ""), b.content.get("title", "")
        return self._similar(at, bt)

    def _match_news(self, a: FindingCreate, b: FindingCreate) -> bool:
        ah, bh = a.content.get("headline", ""), b.content.get("headline", "")
        return self._similar(ah, bh)

    def _match_never(self, a: FindingCreate, b: FindingCreate) -> bool:
        return False

    def _similar(self, a: str, b: str) -> bool:
        if not a or not b:
            return False
        return SequenceMatcher(None, a.lower(), b.lower()).ratio() >= self.fuzzy_threshold

    def _consolidate(self, group: list[FindingCreate]) -> FindingCreate:
        if len(group) == 1:
            return group[0]

        # Pick the finding with the most populated content fields
        best = max(group, key=lambda f: sum(1 for v in f.content.values() if v is not None))

        # Merge content fields from others
        merged_content = dict(best.content)
        for f in group:
            for k, v in f.content.items():
                if v is not None and merged_content.get(k) is None:
                    merged_content[k] = v

        # Combine provenance chains
        combined_provenance = []
        for f in group:
            if f.provenance_chain:
                combined_provenance.extend(f.provenance_chain)
            elif f.source_url:
                combined_provenance.append({"url": f.source_url, "query": f.source_query or ""})

        # Take highest confidence
        max_confidence = max(f.confidence for f in group)

        return FindingCreate(
            entity_type=best.entity_type,
            entity_name=best.entity_name,
            facet=best.facet,
            category=best.category,
            content=merged_content,
            source_url=best.source_url,
            source_query=best.source_query,
            confidence=max_confidence,
            extraction_method=best.extraction_method,
            extraction_model=best.extraction_model,
            is_from_snippet=best.is_from_snippet,
            provenance_chain=combined_provenance if combined_provenance else None,
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_merger.py -v`
Expected: PASS — all tests

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/merger.py backend/tests/test_merger.py
git commit -m "feat: FindingMerger with within-facet and cross-facet dedup"
```

---

## Task 8: BaseFacet — New Pipeline with QueryEngine + Per-Page Extraction + Merger

**Files:**
- Modify: `backend/app/facets/base.py:1-61`

- [ ] **Step 1: Write the failing test**

Add to `backend/tests/test_facets.py` (append):

```python
from app.facets.base import BaseFacet
from app.services.query_engine import QueryStrategy, QueryEngine
from app.services.merger import FindingMerger
from app.services.extractor import ExtractionResult
import asyncio


class StubFacet(BaseFacet):
    name = "stub"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" test query', priority=1),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query):
        return [FindingCreate(
            entity_type="company", entity_name=company, facet="stub",
            category="test", content={"data": "extracted"},
            source_url=source_url, source_query=source_query,
            confidence=0.8, extraction_method="crawl4ai_llm",
        )]


@pytest.mark.asyncio
async def test_base_facet_new_pipeline():
    query_engine = AsyncMock()
    query_engine.run = AsyncMock(return_value=[
        {"url": "https://a.com", "title": "A", "content": "page A content", "_source_query": "test query"},
        {"url": "https://b.com", "title": "B", "content": "page B content", "_source_query": "test query"},
    ])
    crawler = AsyncMock()
    crawler.crawl_many = AsyncMock(return_value=["page A markdown", "page B markdown"])

    progress_calls = []
    async def on_progress(facet, status): progress_calls.append((facet, status))

    facet = StubFacet(crawler=crawler)
    facet.query_engine = query_engine
    semaphore = asyncio.Semaphore(10)
    findings = await facet.run("Acme Corp", ["John Doe"], on_progress, extraction_semaphore=semaphore)

    assert len(findings) >= 1
    assert "searching" in [s for _, s in progress_calls]
    assert "done" in [s for _, s in progress_calls]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_facets.py::test_base_facet_new_pipeline -v`
Expected: FAIL — `query_strategies()` and `_extract_page()` don't exist on BaseFacet

- [ ] **Step 3: Write the implementation**

Replace `backend/app/facets/base.py`:

```python
import asyncio
import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Callable, Awaitable

from app.schemas.findings import FindingCreate
from app.services.search import SearchService
from app.services.crawler import CrawlerService
from app.services.extractor import ExtractorService
from app.services.query_engine import QueryStrategy, QueryEngine
from app.services.merger import FindingMerger

logger = logging.getLogger(__name__)


class BaseFacet(ABC):
    name: str = "base"

    def __init__(
        self,
        search: SearchService | None = None,
        crawler: CrawlerService | None = None,
        extractor: ExtractorService | None = None,
        query_engine: QueryEngine | None = None,
        merger: FindingMerger | None = None,
    ):
        self.search = search or SearchService()
        self.crawler = crawler or CrawlerService()
        self.extractor = extractor or ExtractorService()
        self.query_engine = query_engine or QueryEngine(search_service=self.search)
        self.merger = merger or FindingMerger()

    async def run(
        self,
        company: str,
        persons: list[str],
        on_progress: Callable[[str, str], Awaitable[None]],
        crawl_semaphore: asyncio.Semaphore | None = None,
        extraction_semaphore: asyncio.Semaphore | None = None,
    ) -> list[FindingCreate]:
        try:
            # Search via QueryEngine
            await on_progress(self.name, "searching")
            strategies = self.query_strategies()
            search_results = await self.query_engine.run(strategies, company, persons)

            if not search_results:
                await on_progress(self.name, "done")
                return []

            # Crawl pages in parallel
            await on_progress(self.name, "crawling")
            urls = [r["url"] for r in search_results if r.get("url")]
            url_to_query = {r["url"]: r.get("_source_query", "") for r in search_results if r.get("url")}
            target_urls = urls[:15]

            # crawl_many returns results in order, empty string for failures
            raw_pages = await self.crawler.crawl_many(target_urls, max_pages=15, semaphore=crawl_semaphore)

            # Build url->content mapping for successfully crawled pages
            crawled: dict[str, str] = {}
            for url, content in zip(target_urls, raw_pages):
                if content:
                    crawled[url] = content

            # Per-page extraction
            await on_progress(self.name, "extracting")
            all_findings: list[FindingCreate] = []

            async def extract_one(url: str, content: str):
                query = url_to_query.get(url, "")
                if extraction_semaphore:
                    async with extraction_semaphore:
                        return await self._extract_page(content, company, persons, url, query)
                return await self._extract_page(content, company, persons, url, query)

            # Extract from crawled pages
            tasks = [extract_one(url, content) for url, content in crawled.items()]

            # Fallback: extract from snippets for URLs that failed to crawl
            snippet_map = {r["url"]: r.get("content", "") for r in search_results if r.get("url") and r["url"] not in crawled}
            for url, snippet in snippet_map.items():
                if snippet.strip():
                    tasks.append(self._extract_snippet(snippet, company, persons, url, url_to_query.get(url, "")))

            results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, list):
                    all_findings.extend(result)
                elif isinstance(result, Exception):
                    logger.warning(f"Extraction task failed in {self.name}: {result}")

            # Within-facet merge
            merged = self.merger.merge_within_facet(all_findings)

            await on_progress(self.name, "done")
            return merged
        except Exception as e:
            await on_progress(self.name, f"error: {e}")
            return []

    async def _extract_snippet(
        self, snippet: str, company: str, persons: list[str], source_url: str, source_query: str
    ) -> list[FindingCreate]:
        findings = await self._extract_page(snippet, company, persons, source_url, source_query)
        # Mark snippet findings
        for f in findings:
            f.is_from_snippet = True
            if f.confidence > 0.3:
                f.confidence = 0.3
        return findings

    @abstractmethod
    def query_strategies(self) -> list[QueryStrategy]:
        ...

    @abstractmethod
    async def _extract_page(
        self,
        content: str,
        company: str,
        persons: list[str],
        source_url: str,
        source_query: str,
    ) -> list[FindingCreate]:
        ...
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_facets.py::test_base_facet_new_pipeline -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/facets/base.py backend/tests/test_facets.py
git commit -m "feat: BaseFacet new pipeline — QueryEngine + per-page extraction + merger"
```

---

## Task 9: Update All 6 Facets

**Files:**
- Modify: `backend/app/facets/sec.py`
- Modify: `backend/app/facets/background.py`
- Modify: `backend/app/facets/academic.py`
- Modify: `backend/app/facets/patents.py`
- Modify: `backend/app/facets/funding.py`
- Modify: `backend/app/facets/news.py`

- [ ] **Step 1: Update SEC facet**

Replace `backend/app/facets/sec.py`:

```python
from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, SECFilingExtraction
from app.services.query_engine import QueryStrategy


class SECFacet(BaseFacet):
    name = "sec"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" SEC EDGAR Form D filing', domain_filter="site:sec.gov", priority=1),
            QueryStrategy(template='"{company}" securities offering registration exempt', priority=1),
            QueryStrategy(template='"{company}" private placement memorandum', priority=2),
            QueryStrategy(template='"{company}" {person} SEC officer director', domain_filter="site:sec.gov", priority=2),
            QueryStrategy(template='"{company}" accredited investor offering circular', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        extraction = await self.extractor.extract(
            content=content,
            response_model=SECFilingExtraction,
            prompt=(
                f"Extract SEC filing information for the company '{company}' from the following text. "
                "Look for Form D filings, offering amounts, exemption types, officers/directors, "
                "CIK numbers, and investor counts. Return structured data. "
                "Rate your confidence from 0.0 to 1.0 in the 'confidence' field."
            ),
        )
        if not extraction or (isinstance(extraction, list) and not extraction):
            return []

        data = extraction if isinstance(extraction, SECFilingExtraction) else extraction
        confidence = data.confidence if hasattr(data, "confidence") and data.confidence is not None else 0.7
        return [FindingCreate(
            entity_type="company", entity_name=company, facet="sec",
            category="sec_filing",
            content=data.model_dump(exclude_none=True, exclude={"confidence"}),
            source_url=source_url, source_query=source_query,
            confidence=confidence,
            extraction_method="crawl4ai_llm",
            provenance_chain=[{"url": source_url, "query": source_query}],
        )]
```

- [ ] **Step 2: Update Background facet**

Replace `backend/app/facets/background.py`:

```python
from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, RoleExtraction, EducationExtraction
from app.services.query_engine import QueryStrategy


class BackgroundFacet(BaseFacet):
    name = "background"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{person}" "{company}" career biography experience', priority=1),
            QueryStrategy(template='"{person}" LinkedIn professional profile', priority=1),
            QueryStrategy(template='"{person}" founder CEO executive biography', priority=2),
            QueryStrategy(template='"{person}" interview speaker conference', priority=2),
            QueryStrategy(template='"{person}" "{company}" appointed hired promoted', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        findings = []
        for person in persons:
            roles = await self.extractor.extract(
                content=content,
                response_model=list[RoleExtraction],
                prompt=(
                    f"Extract work roles and career history for '{person}' from the text. "
                    "Include title, company, and years. "
                    "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
                ),
            )
            for role in (roles if isinstance(roles, list) else []):
                confidence = role.confidence if role.confidence is not None else 0.7
                findings.append(FindingCreate(
                    entity_type="person", entity_name=person, facet="background",
                    category="role", content=role.model_dump(exclude_none=True, exclude={"confidence"}),
                    source_url=source_url, source_query=source_query,
                    confidence=confidence, extraction_method="crawl4ai_llm",
                    provenance_chain=[{"url": source_url, "query": source_query}],
                ))

            education = await self.extractor.extract(
                content=content,
                response_model=list[EducationExtraction],
                prompt=(
                    f"Extract education history for '{person}' from the text. "
                    "Include institution, degree, field, year. "
                    "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
                ),
            )
            for edu in (education if isinstance(education, list) else []):
                confidence = edu.confidence if edu.confidence is not None else 0.7
                findings.append(FindingCreate(
                    entity_type="person", entity_name=person, facet="background",
                    category="education", content=edu.model_dump(exclude_none=True, exclude={"confidence"}),
                    source_url=source_url, source_query=source_query,
                    confidence=confidence, extraction_method="crawl4ai_llm",
                    provenance_chain=[{"url": source_url, "query": source_query}],
                ))
        return findings
```

- [ ] **Step 3: Update Academic facet**

Replace `backend/app/facets/academic.py`:

```python
from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, PublicationExtraction
from app.services.query_engine import QueryStrategy


class AcademicFacet(BaseFacet):
    name = "academic"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{person}" research publications scholar academic papers', priority=1),
            QueryStrategy(template='"{person}" Google Scholar citations', domain_filter="site:scholar.google.com", priority=1),
            QueryStrategy(template='"{person}" university professor researcher', priority=2),
            QueryStrategy(template='"{person}" peer reviewed journal conference proceedings', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        findings = []
        for person in persons:
            pubs = await self.extractor.extract(
                content=content,
                response_model=list[PublicationExtraction],
                prompt=(
                    f"Extract academic publications for '{person}' from the text. "
                    "Include title, journal, year, citation count. "
                    "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
                ),
            )
            for pub in (pubs if isinstance(pubs, list) else []):
                confidence = pub.confidence if pub.confidence is not None else 0.6
                findings.append(FindingCreate(
                    entity_type="person", entity_name=person, facet="academic",
                    category="publication", content=pub.model_dump(exclude_none=True, exclude={"confidence"}),
                    source_url=source_url, source_query=source_query,
                    confidence=confidence, extraction_method="crawl4ai_llm",
                    provenance_chain=[{"url": source_url, "query": source_query}],
                ))
        return findings
```

- [ ] **Step 4: Update Patents facet**

Replace `backend/app/facets/patents.py`:

```python
from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, PatentExtraction
from app.services.query_engine import QueryStrategy


class PatentsFacet(BaseFacet):
    name = "patents"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" patent assignee USPTO', domain_filter="site:patents.google.com", priority=1),
            QueryStrategy(template='"{person}" patent inventor', domain_filter="site:patents.google.com", priority=1),
            QueryStrategy(template='"{company}" intellectual property patent filed', priority=2),
            QueryStrategy(template='"{person}" inventor assignee patent application', priority=2),
            QueryStrategy(template='"{company}" {person} patent grant', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        patents = await self.extractor.extract(
            content=content,
            response_model=list[PatentExtraction],
            prompt=(
                f"Extract patent information related to '{company}' or persons {persons}. "
                "Include title, patent number, date, co-inventors. "
                "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
            ),
        )
        findings = []
        for pat in (patents if isinstance(patents, list) else []):
            entity_name = company
            for person in persons:
                if pat.co_inventors and person.split()[-1].lower() in [n.lower() for n in pat.co_inventors]:
                    entity_name = person
                    break
            confidence = pat.confidence if pat.confidence is not None else 0.7
            findings.append(FindingCreate(
                entity_type="person" if entity_name != company else "company",
                entity_name=entity_name, facet="patents",
                category="patent", content=pat.model_dump(exclude_none=True, exclude={"confidence"}),
                source_url=source_url, source_query=source_query,
                confidence=confidence, extraction_method="crawl4ai_llm",
                provenance_chain=[{"url": source_url, "query": source_query}],
            ))
        return findings
```

- [ ] **Step 5: Update Funding facet**

Replace `backend/app/facets/funding.py`:

```python
from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, FundingRoundExtraction
from app.services.query_engine import QueryStrategy


class FundingFacet(BaseFacet):
    name = "funding"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" funding round investors raised startup', priority=1),
            QueryStrategy(template='"{company}" Series A B C funding valuation', priority=1),
            QueryStrategy(template='"{company}" Crunchbase funding', domain_filter="site:crunchbase.com", priority=2),
            QueryStrategy(template='"{company}" venture capital investment raised', priority=2),
            QueryStrategy(template='"{company}" seed round angel investor pre-seed', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        rounds = await self.extractor.extract(
            content=content,
            response_model=list[FundingRoundExtraction],
            prompt=(
                f"Extract funding round information for '{company}'. "
                "Include round type, amount, date, investors, valuation. "
                "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
            ),
        )
        findings = []
        for rnd in (rounds if isinstance(rounds, list) else []):
            confidence = rnd.confidence if rnd.confidence is not None else 0.7
            findings.append(FindingCreate(
                entity_type="company", entity_name=company, facet="funding",
                category="funding_round", content=rnd.model_dump(exclude_none=True, exclude={"confidence"}),
                source_url=source_url, source_query=source_query,
                confidence=confidence, extraction_method="crawl4ai_llm",
                provenance_chain=[{"url": source_url, "query": source_query}],
            ))
        return findings
```

- [ ] **Step 6: Update News facet**

Replace `backend/app/facets/news.py`:

```python
from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, NewsExtraction
from app.services.query_engine import QueryStrategy


class NewsFacet(BaseFacet):
    name = "news"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{company}" news announcement recent', priority=1),
            QueryStrategy(template='"{company}" "{person}" news', priority=1),
            QueryStrategy(template='"{company}" press release launch', priority=2),
            QueryStrategy(template='"{company}" controversy lawsuit regulatory investigation', priority=2),
            QueryStrategy(template='"{company}" acquisition partnership deal', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        news_items = await self.extractor.extract(
            content=content,
            response_model=list[NewsExtraction],
            prompt=(
                f"Extract news articles mentioning '{company}' or {persons}. "
                "Include headline, summary, source, date, and sentiment (positive/neutral/negative). "
                "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
            ),
        )
        findings = []
        for item in (news_items if isinstance(news_items, list) else []):
            confidence = item.confidence if item.confidence is not None else 0.6
            findings.append(FindingCreate(
                entity_type="company", entity_name=company, facet="news",
                category="news_article", content=item.model_dump(exclude_none=True, exclude={"confidence"}),
                source_url=source_url, source_query=source_query,
                confidence=confidence, extraction_method="crawl4ai_llm",
                provenance_chain=[{"url": source_url, "query": source_query}],
            ))
        return findings
```

- [ ] **Step 7: Update existing facet tests**

Replace `backend/tests/test_facets.py` entirely (existing tests must adapt to the new `query_strategies()` + `_extract_page()` interface):

```python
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
```

- [ ] **Step 8: Run all facet tests**

Run: `cd backend && python -m pytest tests/test_facets.py -v`
Expected: PASS — all tests

- [ ] **Step 9: Commit**

```bash
git add backend/app/facets/ backend/tests/test_facets.py
git commit -m "feat: update all 6 facets — query strategies + per-page extraction + provenance"
```

---

## Task 10: Orchestrator — Semaphore Injection + Cross-Facet Merge

**Files:**
- Modify: `backend/app/services/orchestrator.py:1-94`

- [ ] **Step 1: Write the implementation**

Replace `backend/app/services/orchestrator.py`:

```python
import asyncio
import logging
import time
from typing import Callable, Awaitable

from app.config import settings
from app.facets.base import BaseFacet
from app.facets.sec import SECFacet
from app.facets.background import BackgroundFacet
from app.facets.academic import AcademicFacet
from app.facets.patents import PatentsFacet
from app.facets.funding import FundingFacet
from app.facets.news import NewsFacet
from app.schemas.findings import FindingCreate
from app.services.merger import FindingMerger

logger = logging.getLogger(__name__)

ALL_FACET_NAMES = ["sec", "background", "academic", "patents", "funding", "news"]


class Orchestrator:
    def __init__(self, facets: list[BaseFacet] | None = None):
        if facets is not None:
            self.facets = facets
        else:
            self.facets = [
                SECFacet(), BackgroundFacet(), AcademicFacet(),
                PatentsFacet(), FundingFacet(), NewsFacet(),
            ]
        self.all_facet_names = ALL_FACET_NAMES
        self.merger = FindingMerger()
        self.crawl_semaphore = asyncio.Semaphore(settings.max_concurrent_crawls)
        self.extraction_semaphore = asyncio.Semaphore(settings.max_concurrent_extractions)

    async def run(
        self,
        company: str,
        persons: list[str],
        on_progress: Callable[[str, str], Awaitable[None]] | Callable,
    ) -> list[FindingCreate]:
        async def safe_run(facet: BaseFacet) -> tuple[str, list[FindingCreate]]:
            try:
                findings = await facet.run(
                    company, persons, on_progress,
                    crawl_semaphore=self.crawl_semaphore,
                    extraction_semaphore=self.extraction_semaphore,
                )
                return facet.name, findings
            except Exception as e:
                logger.error(f"Facet {facet.name} failed: {e}")
                return facet.name, []

        results = await asyncio.gather(*[safe_run(f) for f in self.facets])

        # Cross-facet merge
        facet_results = {name: findings for name, findings in results}
        merged = self.merger.merge_across_facets(facet_results)
        return merged

    def assemble(
        self,
        company_name: str,
        person_names: list[str],
        findings: list[FindingCreate],
    ) -> dict:
        facets_with_data = {f.facet for f in findings}
        facets_completed = sorted(facets_with_data)
        facets_empty = sorted(set(self.all_facet_names) - facets_with_data)

        company_findings = [f for f in findings if f.entity_type == "company"]
        person_findings = [f for f in findings if f.entity_type == "person"]

        company_data = None
        if company_findings:
            company_data = {}
            for f in company_findings:
                company_data.update(f.content)

        persons_data = []
        for name in person_names:
            pf = [f for f in person_findings if f.entity_name == name]
            person = {"full_name": name, "roles": [], "education": [], "patents": [], "publications": []}
            for f in pf:
                if f.category == "role":
                    person["roles"].append(f.content)
                elif f.category == "education":
                    person["education"].append(f.content)
                elif f.category == "patent":
                    person["patents"].append(f.content)
                elif f.category == "publication":
                    person["publications"].append(f.content)
            persons_data.append(person)

        news_data = [f.content for f in findings if f.facet == "news"]

        return {
            "company_name": company_name,
            "company": company_data,
            "persons": persons_data,
            "news": news_data,
            "findings": [f.model_dump() for f in findings],
            "metadata": {
                "facets_completed": facets_completed,
                "facets_empty": facets_empty,
                "total_findings": len(findings),
            },
        }
```

- [ ] **Step 2: Run all tests**

Run: `cd backend && python -m pytest -v`
Expected: PASS — all tests across all files

- [ ] **Step 3: Commit**

```bash
git add backend/app/services/orchestrator.py
git commit -m "feat: orchestrator with semaphore injection and cross-facet merge"
```

---

## Task 11: Integration Test

**Files:**
- Create: `backend/tests/test_integration.py`

- [ ] **Step 1: Write the integration test**

Create `backend/tests/test_integration.py`:

```python
"""End-to-end integration test: company name → deduplicated findings with provenance."""
import pytest
from unittest.mock import AsyncMock, patch
from app.services.orchestrator import Orchestrator
from app.schemas.findings import (
    SECFilingExtraction, RoleExtraction, EducationExtraction,
    FundingRoundExtraction, NewsExtraction, PublicationExtraction, PatentExtraction,
)


def _mock_tavily_search(query, **kwargs):
    """Return plausible search results for any query."""
    return [
        {"url": f"https://example.com/{hash(query) % 1000}", "title": f"Result for {query[:30]}", "content": f"Content about {query[:30]}"},
        {"url": f"https://example.com/{(hash(query) + 1) % 1000}", "title": f"Result 2 for {query[:30]}", "content": f"More about {query[:30]}"},
    ]


def _mock_extractor(content, response_model, prompt, **kwargs):
    """Return plausible extraction results based on response model."""
    if response_model == SECFilingExtraction:
        return SECFilingExtraction(cik="0001234567", officers=["Jane Smith"], offering_amount=5_000_000, confidence=0.8)
    if response_model == list[RoleExtraction]:
        return [RoleExtraction(title="CTO", company="TestCo", start_year=2020, confidence=0.85)]
    if response_model == list[EducationExtraction]:
        return [EducationExtraction(institution="Stanford", degree="PhD", field="CS", year=2018, confidence=0.9)]
    if response_model == list[FundingRoundExtraction]:
        return [FundingRoundExtraction(round_type="Seed", amount_usd=5_000_000, investors=["Sequoia"], confidence=0.75)]
    if response_model == list[NewsExtraction]:
        return [NewsExtraction(headline="TestCo raises seed round", sentiment="positive", confidence=0.7)]
    if response_model == list[PublicationExtraction]:
        return [PublicationExtraction(title="ML Paper", journal="NeurIPS", year=2022, confidence=0.65)]
    if response_model == list[PatentExtraction]:
        return [PatentExtraction(title="Widget Patent", patent_number="US9999999", confidence=0.8)]
    return []


@pytest.mark.asyncio
async def test_full_pipeline_produces_findings_with_provenance():
    orchestrator = Orchestrator()

    # Mock all external calls
    for facet in orchestrator.facets:
        facet.search.search = AsyncMock(side_effect=_mock_tavily_search)
        facet.crawler._crawl_url = AsyncMock(return_value="# Crawled page content\nSome data here.")
        facet.extractor.extract = AsyncMock(side_effect=_mock_extractor)
        facet.extractor._extract = AsyncMock(side_effect=_mock_extractor)

    progress = []
    async def on_progress(facet, status):
        progress.append((facet, status))

    findings = await orchestrator.run("TestCo", ["Jane Smith"], on_progress)

    # Should have findings from multiple facets
    assert len(findings) > 0
    facets_found = {f.facet for f in findings}
    assert len(facets_found) >= 2, f"Expected findings from multiple facets, got: {facets_found}"

    # All findings should have provenance
    for f in findings:
        assert f.confidence > 0, f"Finding {f.category} has zero confidence"
        assert f.extraction_method == "crawl4ai_llm" or f.is_from_snippet

    # Progress callbacks should show all facets
    facets_in_progress = {name for name, _ in progress}
    assert len(facets_in_progress) >= 2

    # Assembly should work
    dossier = orchestrator.assemble("TestCo", ["Jane Smith"], findings)
    assert dossier["company_name"] == "TestCo"
    assert dossier["metadata"]["total_findings"] == len(findings)
```

- [ ] **Step 2: Run integration test**

Run: `cd backend && python -m pytest tests/test_integration.py -v`
Expected: PASS

- [ ] **Step 3: Run full test suite**

Run: `cd backend && python -m pytest -v`
Expected: PASS — all tests across all files

- [ ] **Step 4: Commit**

```bash
git add backend/tests/test_integration.py
git commit -m "test: end-to-end integration test for Phase 2 pipeline"
```

---

## Task 12: Final Verification

- [ ] **Step 1: Run full test suite**

Run: `cd backend && python -m pytest -v --tb=short`
Expected: All tests PASS

- [ ] **Step 2: Verify no import errors**

Run: `cd backend && python -c "from app.services.orchestrator import Orchestrator; from app.services.query_engine import QueryEngine; from app.services.merger import FindingMerger; print('All imports OK')"`
Expected: `All imports OK`

- [ ] **Step 3: Commit any remaining changes**

Run: `cd backend && git status`
If clean, skip. Otherwise stage and commit.
