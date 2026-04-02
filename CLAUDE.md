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

### Frontend
```bash
# Install frontend
cd frontend && npm install

# Run dev server (proxies API to backend on :8000)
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
- `backend/app/models/` -- Pydantic models: Project, Exploration, Source, Finding
- `backend/app/services/` -- search (Tavily), crawler (Crawl4AI), extractor (Instructor), planner (LLM), merger
- `backend/app/engine/exploration.py` -- ExplorationEngine (orchestrates pipeline)
- `backend/app/store/project_store.py` -- JSON flat-file persistence
- `backend/app/routers/` -- FastAPI endpoints: projects, explorations, findings
- `backend/app/cli/main.py` -- typer CLI
- `frontend/src/` -- React + Vite + Tailwind dashboard (Neon Noir theme)
- `frontend/src/components/` -- Console, LiveResults, KBBrowser, TopBar, FindingCard
- `frontend/src/hooks/` -- useProjects, useFindings, useWebSocket
- `frontend/src/lib/` -- API client, command parser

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
