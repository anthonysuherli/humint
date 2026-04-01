# CLAUDE.md

This file provides guidance to Claude Code when working with this repository.

## What is this

Due diligence data collector for early-stage companies. An analyst inputs a company name + person names, and the system searches the web across 6 facets (SEC filings, founder background, academic publications, patents, funding history, news), extracts structured data via LLM, and produces a dossier report.

## Commands

### Backend
```bash
# Start PostgreSQL
docker compose up -d

# Install backend
pip install -e ".[dev]"

# Run migrations
cd backend && alembic upgrade head

# Run API server
cd backend && python -m uvicorn app.main:app --reload

# Run all tests
cd backend && python -m pytest -v
```

## Architecture

### Pipeline Flow
1. `POST /investigate` with `{company, persons}` -- starts async investigation
2. Orchestrator fans out 6 facets concurrently via asyncio.gather()
3. Each facet: Tavily search -> Crawl4AI deep extraction -> Instructor + Claude LLM -> Pydantic findings
4. Results assembled into composite dossier
5. `GET /investigate/{id}` returns JSON, `/report` returns HTML dossier

### Facets
- **SEC** -- Form D filings, officers, offering amounts
- **Background** -- work history, education, career bio
- **Academic** -- research publications, citations
- **Patents** -- patent filings by inventor/company
- **Funding** -- funding rounds, investors, valuation
- **News** -- press coverage, adverse media, sentiment

### Key Files
- `backend/app/facets/` -- one file per facet, all extend BaseFacet
- `backend/app/services/` -- search (Tavily), crawler (Crawl4AI), extractor (Instructor)
- `backend/app/services/orchestrator.py` -- async fan-out + result assembly
- `backend/app/routers/investigate.py` -- API endpoints + WebSocket progress
- `backend/app/templates/report.html` -- Jinja2 dossier template
- `backend/app/models.py` -- SQLAlchemy models: Investigation, Company, Person, NewsItem, Finding

### Environment
- Requires `.env` with `ANTHROPIC_API_KEY`, `TAVILY_API_KEY`, `DATABASE_URL`
- PostgreSQL 16 via docker-compose
- Python 3.11+
