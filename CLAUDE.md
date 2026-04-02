# CLAUDE.md

This file provides guidance to Claude Code when working with this repository.

## What is this

Delapan -- a general-purpose, project-scoped knowledge base. Users create projects, run free-form explorations (web search + crawl + LLM extraction), and accumulate structured findings with source provenance over time. JSON flat-file persistence under `~/.delapan/<project>/`.

## Commands

### Backend
```bash
# Install backend
pip install -e ".[dev]"

# Run API server (port 8001 to match frontend proxy)
cd backend && python -m uvicorn app.main:app --reload --port 8001

# Run all tests
cd backend && python -m pytest -v

# CLI
delapan project create "my-project"
delapan explore "my-project" "What funding has Anduril raised?"
delapan findings "my-project"
```

### Frontend
```bash
# Install frontend
cd frontend && npm install

# Run dev server (proxies API to backend on :8001)
cd frontend && npm run dev

# Build for production
cd frontend && npm run build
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
- `backend/app/config.py` -- Settings: LLM models, thresholds, API keys via pydantic-settings
- `backend/app/models/` -- Pydantic models: Project, Exploration (+ Source, SearchQuery, ExplorationPlan), Finding
- `backend/app/services/` -- search (Tavily), crawler (Crawl4AI), extractor (Instructor), planner (LLM), merger, query_engine
- `backend/app/engine/exploration.py` -- ExplorationEngine (orchestrates 7-phase pipeline)
- `backend/app/store/project_store.py` -- JSON flat-file persistence
- `backend/app/routers/` -- FastAPI endpoints: projects, explorations (+ WebSocket), findings
- `backend/app/cli/main.py` -- Typer CLI
- `frontend/src/` -- React + Vite + Tailwind dashboard (Neon Noir theme)
- `frontend/src/components/` -- Console, LiveResults, KBBrowser, TopBar, FindingCard, CategoryBadge, HelpPanel
- `frontend/src/hooks/` -- useProjects, useFindings, useWebSocket
- `frontend/src/lib/` -- API client (`api.ts`), command parser (`parseCommand.ts`)

### Storage
```
~/.delapan/<project-name>/
  project.json
  explorations/<date>-<id>.json
  findings/<exploration-id>/finding-001.json
```

### Testing
- pytest-asyncio with `asyncio_mode = "auto"` (see `pyproject.toml`)
- Tests: test_api, test_cli, test_exploration_engine, test_models, test_planner, test_services_adapted, test_store
- Fixtures in `backend/tests/conftest.py`

### LLM Configuration
- Default model: `anthropic/claude-sonnet-4-20250514` (via litellm + instructor)
- Fallback model: `anthropic/claude-haiku-3-5-20241022`
- Configurable in `backend/app/config.py` or via env vars

### Environment
- Requires `.env` with `ANTHROPIC_API_KEY`, `TAVILY_API_KEY`
- Python 3.11+, Node 18+
- Windows: crawler has ProactorEventLoop and UTF-8 encoding workarounds
