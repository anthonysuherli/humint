# Phase 2 Design: Query Engine Overhaul

## Problem

Phase 1's DD scraper uses a single web search query per facet. For less-prominent companies (e.g., Oklo got 1/6 facets, Typedream got 0/6), this yields empty results. Additionally, all crawled pages are concatenated and truncated to 50k chars for one LLM call, losing content and making provenance tracking impossible.

## Goals

- Maximize recall: surface findings for early-stage and low-profile companies
- Per-page extraction with full provenance tracking
- Deduplicate and merge findings across pages and facets
- LLM-assessed confidence scores (not hardcoded)
- Aggressive cost posture: completeness over economy

## Non-Goals

- Direct API collectors (SEC EDGAR, USPTO, Crunchbase) — deferred to Phase 3
- Report/UI improvements — dossier template unchanged
- New facets — same 6 facets as Phase 1

## Architecture Overview

```
Company + Persons
       │
       ▼
   QueryEngine
   (multi-query, priority tiers, URL dedup)
       │
       ▼
   Crawler (parallel, semaphore-limited)
       │
       ▼
   Per-Page Extractor (parallel, provenance-tagged)
       │
       ▼
   FindingMerger (within-facet dedup)
       │
       ▼
   Orchestrator (cross-facet merge, confidence boost)
       │
       ▼
   Findings with provenance + confidence
```

---

## Section 1: Query Engine & Query Strategies

### New file: `backend/app/services/query_engine.py`

Each facet defines a list of `QueryStrategy` objects instead of building a single query string:

```python
@dataclass
class QueryStrategy:
    template: str          # f-string with {company}, {person} placeholders
    domain_filter: str     # e.g. "site:sec.gov", "" for no filter
    priority: int          # 1=primary, 2=fallback, 3=expansion
    max_results: int       # per-query result cap (default 20)
```

The `QueryEngine` takes a facet's strategies and runs them in phases:

1. **Primary queries** (priority 1) — always run
2. **Score results** — count total results, check if any URLs look domain-relevant
3. **Fallback queries** (priority 2) — run if primary returned < threshold (configurable, default 5)
4. **Expansion queries** (priority 3) — run if fallback still thin (< 3 results)
5. **Deduplicate URLs** across all query results before returning

### Template expansion

The `QueryEngine` expands templates based on placeholders present:
- Templates with only `{company}` — expanded once with the company name
- Templates with `{person}` — expanded once per person in the persons list, producing N queries
- Templates with both `{company}` and `{person}` — expanded once per person with the company name included

### Change to BaseFacet

`_search()` is replaced with `query_strategies()` which returns the facet's `QueryStrategy` list. `BaseFacet.run()` passes the strategies to the `QueryEngine`.

---

## Section 2: Per-Page Extraction Pipeline

### Changes to: `backend/app/services/extractor.py` and `backend/app/facets/base.py`

### New BaseFacet.run() flow

```
search (via QueryEngine)
  → deduplicated URLs
  → crawl each page (parallel, semaphore-limited)
  → for each page:
      → extractor.extract(page_content, model, prompt)
      → tag each finding with source_url + source_query
  → collect all page-level findings
  → pass to FindingMerger
```

### ExtractionResult

```python
@dataclass
class ExtractionResult:
    findings: list           # Pydantic model instances
    source_url: str
    source_query: str
    token_count: int         # track actual usage
    model_used: str          # which model handled it
```

### Key changes

- Remove 50k truncation. Add `max_content_per_page` safety cap (default 100k) per page.
- Add `source_metadata` param attached to each extracted object.
- Per-page extractions within a facet run via `asyncio.gather()` with a shared semaphore (default 10 concurrent LLM calls).
- If crawling fails for a URL, extract from the Tavily snippet for that URL as a low-confidence fallback (`is_from_snippet=True`, confidence 0.3).

---

## Section 3: Finding Merger & Deduplication

### New file: `backend/app/services/merger.py`

### Level 1 — Within-facet merge (after each facet completes)

Group findings by type and match on key fields per type:

| Finding Type | Match Keys | Fuzzy |
|---|---|---|
| FundingRound | `(round_type, amount, date)` | amount ±10% |
| Patent | `(patent_number)` or `(title, inventor_name)` | title similarity |
| SEC | `(form_type, filing_date, CIK)` | exact |
| Background | `(person_name, employer, title)` | normalized strings |
| Academic | `(title, first_author)` | title similarity |
| News | `(headline)` | string similarity ≥ 0.85 |

When duplicates found:
- Keep the finding with the most populated fields
- Merge any unique fields from the other
- Combine provenance chains
- Take the higher confidence score

### Level 2 — Cross-facet merge (in orchestrator after all facets complete)

- Only dedup findings that appear in multiple facets
- Match on entity + key identifiers
- Cross-facet corroboration boosts confidence by 0.15 (capped at 1.0)

### Implementation

`FindingMerger` class with `merge_within_facet(findings)` and `merge_across_facets(all_facet_findings)` methods. Uses a pluggable `MatchStrategy` per finding type so each type defines its own key fields and fuzzy thresholds.

---

## Section 4: Data Model — Provenance & Confidence

### Changes to: `backend/app/models.py` + new Alembic migration

New/modified fields on Finding:

```python
class Finding(Base):
    # existing
    id, investigation_id, facet, entity_type, entity_name, category, content (JSON)

    # new
    source_url: str              # URL the finding was extracted from
    source_query: str            # search query that discovered the URL
    confidence_score: float      # LLM-assessed, 0.0-1.0
    extraction_model: str        # "claude-opus-4" or "claude-sonnet-4"
    crawl_timestamp: datetime    # when the page was crawled
    is_from_snippet: bool        # True if extracted from Tavily snippet (not full page)
    provenance_chain: JSON       # list of {url, query, timestamp} if merged from multiple sources
    dedup_group_id: UUID | None  # links duplicate findings that were merged
```

### Confidence scoring

The extractor prompt asks the LLM to self-assess confidence on a 0.0-1.0 scale for each extracted item. Added as a field on every Pydantic extraction model. The merger's cross-facet corroboration boost applies on top.

### Migration

One Alembic migration adding the new columns with defaults (`confidence_score=0.5`, `is_from_snippet=False`, nullable for the rest) so existing data isn't broken.

### Dedup grouping

`dedup_group_id` is a grouping column, not a unique constraint. When the merger consolidates duplicates, it assigns the same UUID to all findings that were merged together, keeps the "winner" (most populated), and deletes the rest. The `dedup_group_id` on the surviving finding links back to the merge event for auditability.

---

## Section 5: Facet Query Strategies

Each facet's `_search()` replaced with `query_strategies()`. Priority tiers: P1=primary (always run), P2=fallback, P3=expansion.

### SEC (5 strategies)

1. `"{company}" SEC EDGAR Form D filing` — `site:sec.gov` (P1)
2. `"{company}" securities offering registration exempt` (P1)
3. `"{company}" private placement memorandum` (P2)
4. `"{company}" {person} SEC officer director` — `site:sec.gov` (P2)
5. `"{company}" accredited investor offering circular` (P3)

### Background (5 per person)

1. `"{person}" "{company}" career biography experience` (P1)
2. `"{person}" LinkedIn professional profile` (P1)
3. `"{person}" founder CEO executive biography` (P2)
4. `"{person}" interview speaker conference` (P2)
5. `"{person}" "{company}" appointed hired promoted` (P3)

### Academic (4 per person)

1. `"{person}" research publications scholar academic papers` (P1)
2. `"{person}" Google Scholar citations` — `site:scholar.google.com` (P1)
3. `"{person}" university professor researcher` (P2)
4. `"{person}" peer reviewed journal conference proceedings` (P3)

### Patents (5 — company + person mix)

1. `"{company}" patent assignee USPTO` — `site:patents.google.com` (P1)
2. `"{person}" patent inventor` — `site:patents.google.com` (P1)
3. `"{company}" intellectual property patent filed` (P2)
4. `"{person}" inventor assignee patent application` (P2)
5. `"{company}" {person} patent grant` (P3)

### Funding (5 strategies)

1. `"{company}" funding round investors raised startup` (P1)
2. `"{company}" Series A B C funding valuation` (P1)
3. `"{company}" Crunchbase funding` — `site:crunchbase.com` (P2)
4. `"{company}" venture capital investment raised` (P2)
5. `"{company}" seed round angel investor pre-seed` (P3)

### News (5 strategies)

1. `"{company}" news announcement recent` (P1)
2. `"{company}" {person} news` — **one query per person, not OR'd** (P1)
3. `"{company}" press release launch` (P2)
4. `"{company}" controversy lawsuit regulatory investigation` (P2)
5. `"{company}" acquisition partnership deal` (P3)

---

## Section 6: Configuration & Concurrency

### Changes to: `backend/app/config.py`

```python
class Settings(BaseSettings):
    # existing
    database_url, anthropic_api_key, tavily_api_key, default_llm_model, fallback_llm_model

    # new — search
    search_depth: str = "advanced"
    default_max_results_per_query: int = 20
    fallback_result_threshold: int = 5
    expansion_result_threshold: int = 3

    # new — crawling
    max_pages_per_facet: int = 15
    max_concurrent_crawls: int = 5
    crawl_timeout_seconds: int = 30

    # new — extraction
    max_content_per_page: int = 100_000
    max_concurrent_extractions: int = 10
    llm_temperature: float = 0.0

    # new — merging
    fuzzy_match_threshold: float = 0.85
    cross_facet_confidence_boost: float = 0.15
    min_confidence_threshold: float = 0.2
```

### Concurrency control

Two `asyncio.Semaphore` instances shared across all facets:
- Crawl semaphore (default 5) — avoids hammering sites
- Extraction semaphore (default 10) — stays within Anthropic rate limits

Injected into BaseFacet via constructor.

---

## Section 7: Error Handling & Testing

### Error handling

- **QueryEngine:** If a Tavily call fails for one query, log and continue with remaining queries. Only fail the facet if all queries for all priority tiers fail.
- **Per-page extraction:** If LLM extraction fails on one page, log and skip. Track `pages_attempted` vs `pages_succeeded` in facet metadata.
- **Crawl failures:** Fall back to Tavily snippet extraction (`is_from_snippet=True`, lower confidence).
- **Rate limiting:** Semaphore + exponential backoff (3 retries, 2/4/8 second delays) on Anthropic 429 responses.

### Testing strategy

- **QueryEngine unit tests:** Verify priority escalation — mock Tavily to return N results, assert P2/P3 queries fire based on thresholds. Test URL deduplication across queries.
- **FindingMerger unit tests:** Feed duplicate/near-duplicate findings, verify merge behavior per type. Test cross-facet confidence boosting. Test fuzzy matching edge cases.
- **Per-page extraction unit tests:** Verify each page gets its own LLM call, provenance metadata attached correctly, snippet fallback works.
- **Updated facet tests:** Each facet tested with new `query_strategies()` method. Verify correct number of strategies per priority tier.
- **Integration test:** End-to-end with mocked Tavily + LLM but real QueryEngine/Merger logic — verifies full pipeline from company name to deduplicated findings with provenance.

### Unchanged

No changes to API endpoints (`/investigate`, `/report`) or the Jinja2 report template. They consume the same Finding model, now with richer data.

---

## Files Changed Summary

| File | Change |
|---|---|
| `backend/app/services/query_engine.py` | **New** — QueryStrategy, QueryEngine |
| `backend/app/services/merger.py` | **New** — FindingMerger, MatchStrategy |
| `backend/app/services/search.py` | Minor — used by QueryEngine internally |
| `backend/app/services/extractor.py` | Modified — per-page extraction, ExtractionResult, source metadata |
| `backend/app/services/crawler.py` | Modified — parallel crawling with semaphore |
| `backend/app/services/orchestrator.py` | Modified — cross-facet merge, semaphore injection |
| `backend/app/facets/base.py` | Modified — new run() flow, query_strategies() interface |
| `backend/app/facets/sec.py` | Modified — query_strategies(), updated _extract() |
| `backend/app/facets/background.py` | Modified — query_strategies(), updated _extract() |
| `backend/app/facets/academic.py` | Modified — query_strategies(), updated _extract() |
| `backend/app/facets/patents.py` | Modified — query_strategies(), updated _extract() |
| `backend/app/facets/funding.py` | Modified — query_strategies(), updated _extract() |
| `backend/app/facets/news.py` | Modified — query_strategies(), updated _extract() |
| `backend/app/config.py` | Modified — new settings |
| `backend/app/models.py` | Modified — provenance fields on Finding |
| `backend/alembic/versions/` | **New** — migration for Finding columns |
| `backend/tests/test_query_engine.py` | **New** |
| `backend/tests/test_merger.py` | **New** |
| `backend/tests/test_services.py` | Modified — per-page extraction tests |
| `backend/tests/test_facets.py` | Modified — query_strategies tests |
| `backend/tests/test_integration.py` | **New** — end-to-end pipeline test |
