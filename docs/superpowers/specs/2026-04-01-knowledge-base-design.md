# Knowledge Base Application Design

**Date:** 2026-04-01
**Status:** Approved
**Branch:** dev

## Overview

A general-purpose, project-scoped knowledge base application. Users create projects, run free-form explorations (searches), and accumulate structured findings with source provenance over time. Phase 1 focuses on knowledge accumulation; a later phase will add user-defined knowledge graph schemas on top of the collected findings.

Built by refactoring delapan-v3: reusing its search (Tavily), crawl (Crawl4AI), and extract (Instructor + Claude) pipeline while replacing the due-diligence-specific facets and orchestrator with a prompt-driven exploration engine.

## Data Model

### Project

A named workspace with its own knowledge base.

```
Project
  id: str (UUID)
  name: str
  description: str | None
  created_at: datetime
  settings: dict
```

### Exploration

A single search session triggered by a prompt.

```
Exploration
  id: str (UUID)
  project_id: str
  prompt: str
  status: "running" | "completed" | "failed"
  search_queries: list[str]
  sources: list[Source]
  finding_count: int
  created_at: datetime
  completed_at: datetime | None
```

### Source

A URL encountered during an exploration.

```
Source
  url: str
  title: str | None
  domain: str
  search_query: str
  was_crawled: bool
  crawled_at: datetime | None
```

### Finding

An LLM-extracted piece of structured knowledge.

```
Finding
  id: str (UUID)
  exploration_id: str
  project_id: str
  category: str
  title: str
  content: dict
  confidence: float (0.0-1.0)
  provenance: list[{url, query}]
  extraction_model: str
  created_at: datetime
  tags: list[str]
```

## Persistence

JSON flat-file storage under `~/.delapan/<project-name>/`:

```
~/.delapan/
└── anduril-research/
    ├── project.json
    ├── explorations/
    │   ├── 2026-04-01-abc123.json
    │   └── 2026-04-01-def456.json
    └── findings/
        ├── abc123/
        │   ├── finding-001.json
        │   └── finding-002.json
        └── def456/
            └── finding-001.json
```

**Design choices:**
- Findings in separate files for independent reference and cross-exploration querying
- Date-prefixed exploration filenames for chronological ordering (short ID = first 8 hex chars of UUID)
- All models are Pydantic: `model_dump_json()` to write, `model_validate_json()` to read
- No indexing — load-and-filter at KB scale (hundreds to low thousands of findings)
- Finding files named sequentially within each exploration directory (finding-001, finding-002, etc.)

### ProjectStore Interface

```python
class ProjectStore:
    create_project(name, description) -> Project
    list_projects() -> list[Project]
    get_project(name) -> Project
    save_exploration(exploration) -> None
    list_explorations(project) -> list[Exploration]
    get_exploration(project, exploration_id) -> Exploration
    save_findings(exploration_id, findings) -> None
    search_findings(project, query=None, category=None, tags=None) -> list[Finding]
```

## Exploration Engine

The core pipeline replacing the facet/orchestrator pattern. Takes a free-form prompt, returns findings.

### Pipeline Flow

```
User prompt
    |
    v
LLM Query Planning
    |  "What funding has Anduril raised?"
    |  -> ["Anduril funding round investors", "Anduril Series E valuation", ...]
    |  -> also returns: extraction prompt, expected categories
    v
Search (Tavily) -- run all queries, deduplicate by URL
    v
Crawl (Crawl4AI) -- top N pages concurrently
    v
Extract (Instructor + Claude) -- per page, guided by planned extraction prompt
    v
Merge -- deduplicate similar findings (reuse existing fuzzy logic)
    v
Persist -- save exploration + findings to ProjectStore
```

### ExplorationPlan

The LLM query planner produces:

```python
class ExplorationPlan:
    search_queries: list[SearchQuery]   # query string + optional domain filter + priority
    extraction_prompt: str              # instructions for the extractor LLM
    expected_categories: list[str]      # e.g., ["funding_round", "investor"]
    finding_title_hint: str             # how to title findings
```

### Key Design Decisions

- **Dynamic extraction**: Categories are not hardcoded. The LLM planner decides what to extract based on the prompt. Extractor returns generic `dict` content rather than typed Pydantic models.
- **Reused services**: SearchService, CrawlerService, ExtractorService, QueryEngine, FindingMerger all kept with minimal changes.
- **ExtractorService change**: Accepts dynamic prompt from ExplorationPlan instead of a typed `response_model`. Returns findings as dicts.

## API

### FastAPI Endpoints

```
Projects:
  POST   /projects                          -> create project
  GET    /projects                          -> list projects
  GET    /projects/{name}                   -> get project + stats

Explorations:
  POST   /projects/{name}/explore           -> run exploration (async, returns ID)
  GET    /projects/{name}/explorations      -> list explorations
  GET    /projects/{name}/explorations/{id} -> get exploration + sources

Findings:
  GET    /projects/{name}/findings          -> query KB (category, tags, query text)
  GET    /projects/{name}/findings/{id}     -> get single finding

Progress:
  WS     /ws/explore/{exploration_id}       -> real-time progress stream
```

`POST /explore` kicks off the exploration engine asynchronously and returns immediately with an exploration ID. Client polls or connects via WebSocket for progress.

### CLI (typer)

```bash
delapan project create "anduril-research" --description "Anduril DD"
delapan project list

delapan explore "anduril-research" "What funding has Anduril raised?"

delapan findings "anduril-research"
delapan findings "anduril-research" --category funding_round
delapan findings "anduril-research" --query "Series E"

delapan exploration list "anduril-research"
delapan exploration show "anduril-research" abc123
```

CLI reads JSON files directly for project/findings queries (no server needed). Calls API server for explore (needs async pipeline).

## What Gets Cut / Kept / Changed

### Cut (DD-specific)

- All 8 facets (`backend/app/facets/`)
- Both orchestrators (`orchestrator.py`, `company_orchestrator.py`)
- DD-specific Pydantic extraction schemas (`RoleExtraction`, `FundingRoundExtraction`, etc.)
- SQLAlchemy models (`Investigation`, `Company`, `Person`, `NewsItem`)
- Report template + HTML generation
- PostgreSQL dependency + Alembic migrations
- Investigation router

### Kept (reused)

- `SearchService` (Tavily wrapper)
- `CrawlerService` (Crawl4AI wrapper)
- `ExtractorService` (Instructor + Claude) -- minor change for dynamic prompts
- `QueryEngine` -- priority-based search with dedup
- `FindingMerger` -- fuzzy matching core logic
- `config.py` -- LLM model settings, concurrency limits

### New

- `ExplorationEngine` -- prompt-to-findings pipeline
- `ProjectStore` -- JSON flat-file persistence
- Pydantic data models: `Project`, `Exploration`, `Source`, `Finding`
- API routers for projects/explorations/findings
- CLI via typer
- LLM query planner (`ExplorationPlan`)

### Changed

- `docker-compose.yml` -- remove PostgreSQL (or make optional)
- `pyproject.toml` -- drop SQLAlchemy/alembic/asyncpg, add typer
- Project structure: remove `facets/`, add `models/`, `engine/`, `store/`, `cli/`

## Project Structure

```
backend/
  app/
    main.py                     # FastAPI app
    config.py                   # Settings (trimmed)
    models/
      project.py                # Project
      exploration.py            # Exploration, Source, ExplorationPlan
      finding.py                # Finding
    services/
      search.py                 # SearchService (Tavily)
      crawler.py                # CrawlerService (Crawl4AI)
      extractor.py              # ExtractorService (Instructor+Claude)
      query_engine.py           # QueryEngine (priority search)
      merger.py                 # FindingMerger (fuzzy dedup)
      planner.py                # NEW: LLM query planner
    engine/
      exploration.py            # NEW: ExplorationEngine
    store/
      project_store.py          # NEW: JSON flat-file persistence
    routers/
      projects.py               # NEW: project CRUD
      explorations.py           # NEW: run + list explorations
      findings.py               # NEW: query KB
    cli/
      main.py                   # NEW: typer CLI
  tests/
  pyproject.toml
```
