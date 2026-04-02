# Delapan

A project-scoped knowledge base that turns free-form questions into structured, source-tracked findings. Ask a question, and Delapan plans search queries, crawls the web, extracts structured data with LLMs, deduplicates results, and persists everything with full provenance.

## How it works

```
Prompt  -->  LLM Planner  -->  Tavily Search  -->  Crawl4AI  -->  LLM Extraction  -->  Fuzzy Merge  -->  JSON Store
```

1. **Plan** -- An LLM generates targeted search queries and extraction instructions from your prompt
2. **Search** -- Tavily runs the queries with priority-based fallback and URL deduplication
3. **Crawl** -- Crawl4AI fetches pages concurrently and converts them to markdown
4. **Extract** -- Instructor + Claude extracts structured findings from each page
5. **Merge** -- Fuzzy title matching deduplicates findings across sources
6. **Persist** -- Findings are saved as JSON flat files under `~/.delapan/<project>/`

## Quick start

### Prerequisites

- Python 3.11+
- Node 18+ (for the dashboard)
- API keys: `ANTHROPIC_API_KEY`, `TAVILY_API_KEY`

### Setup

```bash
# Clone and install backend
git clone <repo-url> && cd delapan-v3
cp .env.example .env  # add your API keys
pip install -e ".[dev]"

# Install frontend
cd frontend && npm install && cd ..
```

### Run

```bash
# Start the API server
cd backend && python -m uvicorn app.main:app --reload --port 8001

# In another terminal, start the dashboard
cd frontend && npm run dev
```

Open [http://localhost:5173](http://localhost:5173) to use the dashboard.

### CLI

```bash
delapan project create "my-project"
delapan explore "my-project" "What funding has Anduril raised?"
delapan findings "my-project"
```

## Dashboard

The frontend is a React + Vite + Tailwind app with a **Neon Noir** terminal aesthetic.

- **Console** -- Type `explore "topic"` or `learn "topic"` to start an exploration
- **Live Results** -- Findings stream in real-time via WebSocket as the pipeline runs
- **KB Browser** -- Search and filter all accumulated findings by category or keyword
- **Help Panel** -- Press `Ctrl+H` for command reference and keyboard shortcuts

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Health check |
| `POST` | `/projects` | Create a project |
| `GET` | `/projects` | List projects |
| `GET` | `/projects/{name}` | Get a project |
| `POST` | `/projects/{name}/explore` | Start an exploration (202 async) |
| `WS` | `/ws/explore/{id}` | Stream exploration progress |
| `GET` | `/projects/{name}/explorations` | List explorations |
| `GET` | `/projects/{name}/explorations/{id}` | Get an exploration |
| `GET` | `/projects/{name}/findings` | Search findings (category, query, tags) |
| `GET` | `/projects/{name}/findings/{id}` | Get a finding |

## Project structure

```
delapan-v3/
  backend/
    app/
      config.py            # Settings (models, thresholds, API keys)
      main.py              # FastAPI app entry point
      models/              # Pydantic: Project, Exploration, Finding
      services/            # search, crawler, extractor, planner, merger, query_engine
      engine/              # ExplorationEngine (orchestrates pipeline)
      store/               # ProjectStore (JSON flat-file persistence)
      routers/             # REST + WebSocket endpoints
      cli/                 # Typer CLI
    tests/                 # pytest + pytest-asyncio
  frontend/
    src/
      components/          # Console, LiveResults, KBBrowser, TopBar, FindingCard, HelpPanel
      hooks/               # useProjects, useFindings, useWebSocket
      lib/                 # API client, command parser
      styles/              # Neon Noir theme (CSS custom properties)
  docs/                    # Design specs and implementation plans
```

## Storage

All data is stored as JSON files:

```
~/.delapan/<project-name>/
  project.json
  explorations/<date>-<id>.json
  findings/<exploration-id>/finding-001.json
```

## Testing

```bash
cd backend && python -m pytest -v
```

Tests cover the API endpoints, CLI commands, exploration engine, data models, planner, services, and persistence store.

## Tech stack

| Layer | Technology |
|-------|------------|
| API | FastAPI, Uvicorn |
| LLM | Anthropic Claude (via litellm + instructor) |
| Search | Tavily |
| Crawling | Crawl4AI |
| Frontend | React 18, Vite, Tailwind CSS, TypeScript |
| CLI | Typer |
| Data | Pydantic v2, JSON flat files |

## License

Private.
