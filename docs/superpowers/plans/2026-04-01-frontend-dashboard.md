# Frontend Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Neon Noir React dashboard with console input, real-time WebSocket streaming, and KB browser — backed by explore/learn search modes.

**Architecture:** Backend adds mode-aware planner prompts and WebSocket streaming to the existing ExplorationEngine. Frontend is a React + Vite + Tailwind SPA that connects via REST + WebSocket. Three-panel layout: console (left), live results (right), KB browser (bottom).

**Tech Stack:** React 18, Vite, Tailwind CSS, TypeScript, WebSocket API, FastAPI WebSocket

**Spec:** `docs/superpowers/specs/2026-04-01-frontend-dashboard-design.md`

---

### Task 1: Backend — Add mode to Exploration model and planner

**Files:**
- Modify: `backend/app/models/exploration.py`
- Modify: `backend/app/services/planner.py`
- Modify: `backend/app/engine/exploration.py`
- Test: `backend/tests/test_planner.py` (extend)
- Test: `backend/tests/test_exploration_engine.py` (extend)

- [ ] **Step 1: Add mode field to Exploration model**

In `backend/app/models/exploration.py`, add `mode` field to the `Exploration` class after the `prompt` field:

```python
class Exploration(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    project_id: str
    prompt: str
    mode: str = "explore"
    status: str = "pending"
    search_queries: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    finding_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None
```

- [ ] **Step 2: Write failing test for mode-specific planner**

Add to `backend/tests/test_planner.py`:

```python
@pytest.mark.asyncio
async def test_plan_with_explore_mode(planner):
    mock_plan = _mock_plan_response()
    with patch.object(planner, "_call_llm", new_callable=AsyncMock, return_value=mock_plan) as mock_call:
        plan = await planner.plan("Anduril funding", mode="explore")
    assert isinstance(plan, ExplorationPlan)
    # Verify _call_llm was called with the prompt and mode
    mock_call.assert_called_once_with("Anduril funding", "explore")


@pytest.mark.asyncio
async def test_plan_with_learn_mode(planner):
    mock_plan = _mock_plan_response()
    with patch.object(planner, "_call_llm", new_callable=AsyncMock, return_value=mock_plan) as mock_call:
        plan = await planner.plan("how do transformers work", mode="learn")
    mock_call.assert_called_once_with("how do transformers work", "learn")
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_planner.py::test_plan_with_explore_mode -v`
Expected: FAIL — `TypeError: plan() got an unexpected keyword argument 'mode'`

- [ ] **Step 4: Implement mode-specific planner prompts**

Replace `backend/app/services/planner.py` with:

```python
import instructor
import litellm

from app.config import settings
from app.models.exploration import ExplorationPlan


_EXPLORE_PROMPT = """\
You are a search query planner for EXPLORATION mode. The user wants to discover \
entities, relationships, and factual data about a subject — who, what, where, when.

Generate 3-6 search queries with priority levels:
- Priority 1: Core queries that directly address the prompt (always run)
- Priority 2: Supplementary queries for additional context (run if few results from P1)

For each query, optionally include a domain_filter (e.g., "site:crunchbase.com") \
if a specific site is particularly relevant.

Also provide:
- extraction_prompt: instructions for extracting entities, relationships, facts, \
and structured data. Be specific about fields to extract.
- expected_categories: labels for finding types (e.g., "funding_round", "person_role", \
"company_info", "partnership")
- finding_title_hint: template for human-readable titles

Focus on discovering concrete facts, entities, and their relationships. \
Prefer exact phrases in quotes for names."""

_LEARN_PROMPT = """\
You are a search query planner for LEARNING mode. The user wants to understand \
concepts, mechanisms, and explanations — how, why, what it means.

Generate 3-6 search queries with priority levels:
- Priority 1: Core queries that directly address the prompt (always run)
- Priority 2: Supplementary queries for deeper context (run if few results from P1)

For each query, optionally include a domain_filter (e.g., "site:arxiv.org") \
if a specific site is particularly relevant for learning material.

Also provide:
- extraction_prompt: instructions for extracting explanations, definitions, \
processes, key concepts, and examples. Be specific about fields to extract.
- expected_categories: labels for finding types (e.g., "definition", "concept", \
"mechanism", "example", "comparison")
- finding_title_hint: template for human-readable titles

Focus on extracting clear explanations and conceptual understanding. \
Prefer authoritative educational sources."""


class PlannerService:
    async def plan(self, prompt: str, mode: str = "explore") -> ExplorationPlan:
        return await self._call_llm(prompt, mode)

    async def _call_llm(self, prompt: str, mode: str = "explore") -> ExplorationPlan:
        system_prompt = _LEARN_PROMPT if mode == "learn" else _EXPLORE_PROMPT
        client = instructor.from_litellm(litellm.acompletion)
        return await client.chat.completions.create(
            model=settings.default_llm_model,
            response_model=ExplorationPlan,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            temperature=settings.llm_temperature,
            max_retries=2,
        )
```

- [ ] **Step 5: Update ExplorationEngine.run() to accept and pass mode**

In `backend/app/engine/exploration.py`, update the `run` method signature and two lines:

```python
    async def run(
        self,
        project_name: str,
        prompt: str,
        mode: str = "explore",
        on_progress: Callable[[str], Awaitable[None]] | None = None,
    ) -> Exploration:
```

Change the Exploration creation line to include mode:
```python
        exploration = Exploration(project_id=project_name, prompt=prompt, mode=mode, status="running")
```

Change the planner call to pass mode:
```python
            plan = await self._planner.plan(prompt, mode=mode)
```

- [ ] **Step 6: Run all tests to verify**

Run: `cd backend && python -m pytest -v`
Expected: All tests PASS (existing tests use default mode="explore")

- [ ] **Step 7: Commit**

```bash
git add backend/app/models/exploration.py backend/app/services/planner.py backend/app/engine/exploration.py backend/tests/test_planner.py
git commit -m "feat: add explore/learn modes to planner and exploration model"
```

---

### Task 2: Backend — WebSocket endpoint and explore route update

**Files:**
- Modify: `backend/app/routers/explorations.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_api.py` (extend)

- [ ] **Step 1: Write failing test for updated explore endpoint**

Add to `backend/tests/test_api.py`:

```python
class TestExploreEndpoint:
    def test_explore_returns_exploration_id(self, client, tmp_store):
        from unittest.mock import patch, AsyncMock
        client.post("/projects", json={"name": "proj"})

        with patch("app.routers.explorations.ExplorationEngine") as MockEngine:
            mock_engine = AsyncMock()
            from app.models import Exploration
            mock_engine.run.return_value = Exploration(
                project_id="proj", prompt="test", mode="explore", status="completed"
            )
            MockEngine.return_value = mock_engine

            resp = client.post("/projects/proj/explore", json={"prompt": "test query", "mode": "explore"})

        assert resp.status_code == 202
        data = resp.json()
        assert "exploration_id" in data
        assert data["status"] == "started"

    def test_explore_with_learn_mode(self, client, tmp_store):
        from unittest.mock import patch, AsyncMock
        client.post("/projects", json={"name": "proj"})

        with patch("app.routers.explorations.ExplorationEngine") as MockEngine:
            mock_engine = AsyncMock()
            from app.models import Exploration
            mock_engine.run.return_value = Exploration(
                project_id="proj", prompt="test", mode="learn", status="completed"
            )
            MockEngine.return_value = mock_engine

            resp = client.post("/projects/proj/explore", json={"prompt": "how do LLMs work", "mode": "learn"})

        assert resp.status_code == 202
        assert resp.json()["status"] == "started"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_api.py::TestExploreEndpoint -v`
Expected: FAIL — `TestExploreEndpoint` class not found or mode not accepted

- [ ] **Step 3: Update explorations router with mode support, exploration_id return, and WebSocket**

Replace `backend/app/routers/explorations.py` with:

```python
import asyncio
import json

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.store.project_store import ProjectStore
from app.engine.exploration import ExplorationEngine
from app.models import Exploration

router = APIRouter(tags=["explorations"])

_store: ProjectStore | None = None

# In-memory dict of exploration_id -> list of WebSocket connections
_ws_connections: dict[str, list[WebSocket]] = {}
# In-memory dict of exploration_id -> list of messages (for late joiners)
_ws_messages: dict[str, list[dict]] = {}


def get_store() -> ProjectStore:
    global _store
    if _store is None:
        _store = ProjectStore()
    return _store


class ExploreRequest(BaseModel):
    prompt: str
    mode: str = "explore"


@router.post("/projects/{project_name}/explore", status_code=202)
async def explore(project_name: str, req: ExploreRequest):
    store = get_store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")

    # Create exploration to get its ID before background task starts
    exploration = Exploration(project_id=project_name, prompt=req.prompt, mode=req.mode, status="running")
    exploration_id = exploration.id
    _ws_messages[exploration_id] = []

    engine = ExplorationEngine(store=store)

    async def _run():
        async def _on_progress(status: str):
            msg = {"type": "progress", "status": status}
            await _broadcast(exploration_id, msg)

        async def _on_finding(finding_data: dict):
            msg = {"type": "finding", "data": finding_data}
            await _broadcast(exploration_id, msg)

        result = await engine.run(
            project_name, req.prompt, mode=req.mode,
            on_progress=_on_progress, on_finding=_on_finding,
        )
        done_msg = {"type": "done", "exploration_id": result.id, "finding_count": result.finding_count}
        await _broadcast(exploration_id, done_msg)

    asyncio.create_task(_run())
    return {"exploration_id": exploration_id, "status": "started"}


@router.websocket("/ws/explore/{exploration_id}")
async def ws_explore(websocket: WebSocket, exploration_id: str):
    await websocket.accept()

    if exploration_id not in _ws_connections:
        _ws_connections[exploration_id] = []
    _ws_connections[exploration_id].append(websocket)

    # Send any messages that already happened (late joiner catch-up)
    for msg in _ws_messages.get(exploration_id, []):
        await websocket.send_json(msg)

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        _ws_connections[exploration_id].remove(websocket)


async def _broadcast(exploration_id: str, msg: dict):
    """Broadcast a message to all connected WebSockets for an exploration."""
    if exploration_id in _ws_messages:
        _ws_messages[exploration_id].append(msg)

    for ws in _ws_connections.get(exploration_id, []):
        try:
            await ws.send_json(msg)
        except Exception:
            pass


@router.get("/projects/{project_name}/explorations")
def list_explorations(project_name: str):
    store = get_store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")
    return [e.model_dump() for e in store.list_explorations(project_name)]


@router.get("/projects/{project_name}/explorations/{exploration_id}")
def get_exploration(project_name: str, exploration_id: str):
    store = get_store()
    try:
        return store.get_exploration(project_name, exploration_id).model_dump()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Exploration not found")
```

- [ ] **Step 4: Add on_finding callback to ExplorationEngine**

In `backend/app/engine/exploration.py`, update the `run` method to accept and call `on_finding`:

Update signature:
```python
    async def run(
        self,
        project_name: str,
        prompt: str,
        mode: str = "explore",
        on_progress: Callable[[str], Awaitable[None]] | None = None,
        on_finding: Callable[[dict], Awaitable[None]] | None = None,
    ) -> Exploration:
```

Add helper after `_progress`:
```python
        async def _emit_finding(finding: Finding) -> None:
            if on_finding:
                await on_finding(finding.model_dump())
```

After building each Finding in Phase 5 (after `findings.append(...)`), add:
```python
                    await _emit_finding(findings[-1])
```

- [ ] **Step 5: Run tests**

Run: `cd backend && python -m pytest -v`
Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add backend/app/routers/explorations.py backend/app/engine/exploration.py backend/tests/test_api.py
git commit -m "feat: add WebSocket streaming and explore/learn mode to API"
```

---

### Task 3: Frontend — Scaffold React + Vite + Tailwind project

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/vite.config.ts`
- Create: `frontend/tailwind.config.ts`
- Create: `frontend/tsconfig.json`
- Create: `frontend/tsconfig.app.json`
- Create: `frontend/index.html`
- Create: `frontend/src/main.tsx`
- Create: `frontend/src/App.tsx`
- Create: `frontend/src/styles/theme.css`
- Create: `frontend/postcss.config.js`

- [ ] **Step 1: Create frontend directory and initialize**

```bash
cd "C:\Users\antho\OneDrive\Documents\Repositories\delapan-v3"
mkdir -p frontend/src/styles
```

- [ ] **Step 2: Create package.json**

```json
{
  "name": "delapan-frontend",
  "private": true,
  "version": "0.3.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1"
  },
  "devDependencies": {
    "@types/react": "^18.3.12",
    "@types/react-dom": "^18.3.1",
    "@vitejs/plugin-react": "^4.3.4",
    "autoprefixer": "^10.4.20",
    "postcss": "^8.4.49",
    "tailwindcss": "^3.4.17",
    "typescript": "^5.6.3",
    "vite": "^6.0.5"
  }
}
```

- [ ] **Step 3: Create vite.config.ts**

```typescript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/projects": "http://localhost:8000",
      "/ws": {
        target: "ws://localhost:8000",
        ws: true,
      },
      "/health": "http://localhost:8000",
    },
  },
});
```

- [ ] **Step 4: Create tailwind.config.ts**

```typescript
import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        neon: "#39ff14",
        "neon-muted": "rgba(57, 255, 20, 0.53)",
        surface: "#1a1a1a",
        bg: "#0a0a0a",
      },
      fontFamily: {
        mono: ['"JetBrains Mono"', "monospace"],
        sans: ["Inter", "sans-serif"],
      },
    },
  },
  plugins: [],
} satisfies Config;
```

- [ ] **Step 5: Create tsconfig files**

`frontend/tsconfig.json`:
```json
{
  "files": [],
  "references": [{ "path": "./tsconfig.app.json" }]
}
```

`frontend/tsconfig.app.json`:
```json
{
  "compilerOptions": {
    "target": "ES2020",
    "useDefineForClassFields": true,
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "isolatedModules": true,
    "moduleDetection": "force",
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,
    "noUncheckedSideEffectImports": true
  },
  "include": ["src"]
}
```

- [ ] **Step 6: Create postcss.config.js**

```javascript
export default {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
};
```

- [ ] **Step 7: Create theme.css**

```css
@tailwind base;
@tailwind components;
@tailwind utilities;

@import url("https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Inter:wght@400;500;600&display=swap");

:root {
  --neon: #39ff14;
  --neon-dim: rgba(57, 255, 20, 0.53);
  --neon-glow: rgba(57, 255, 20, 0.15);
  --bg: #0a0a0a;
  --surface: #1a1a1a;
  --border: rgba(57, 255, 20, 0.2);
  --text: #e0e0e0;
  --text-muted: #888888;
}

body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: "Inter", sans-serif;
}

/* Scrollbar styling */
::-webkit-scrollbar {
  width: 6px;
}
::-webkit-scrollbar-track {
  background: var(--bg);
}
::-webkit-scrollbar-thumb {
  background: rgba(57, 255, 20, 0.27);
  border-radius: 3px;
}
```

- [ ] **Step 8: Create index.html**

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Delapan</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 9: Create main.tsx and App.tsx**

`frontend/src/main.tsx`:
```tsx
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./styles/theme.css";
import App from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
```

`frontend/src/App.tsx`:
```tsx
export default function App() {
  return (
    <div className="min-h-screen bg-bg text-text font-sans">
      <h1 className="text-neon font-mono text-2xl p-4">DELAPAN</h1>
      <p className="text-text-muted px-4">Dashboard coming soon...</p>
    </div>
  );
}
```

- [ ] **Step 10: Install dependencies and verify**

```bash
cd frontend && npm install
npm run dev
```

Open http://localhost:5173 — should show "DELAPAN" in neon green on black background.

- [ ] **Step 11: Commit**

```bash
git add frontend/
echo "node_modules" >> frontend/.gitignore
git add frontend/.gitignore
git commit -m "feat: scaffold React + Vite + Tailwind frontend with Neon Noir theme"
```

---

### Task 4: Frontend — API client and hooks

**Files:**
- Create: `frontend/src/lib/api.ts`
- Create: `frontend/src/lib/parseCommand.ts`
- Create: `frontend/src/hooks/useProjects.ts`
- Create: `frontend/src/hooks/useFindings.ts`
- Create: `frontend/src/hooks/useWebSocket.ts`

- [ ] **Step 1: Create API client**

`frontend/src/lib/api.ts`:
```typescript
const BASE = "";

export async function fetchProjects(): Promise<Project[]> {
  const res = await fetch(`${BASE}/projects`);
  if (!res.ok) throw new Error("Failed to fetch projects");
  return res.json();
}

export async function createProject(name: string, description?: string): Promise<Project> {
  const res = await fetch(`${BASE}/projects`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, description }),
  });
  if (!res.ok) throw new Error("Failed to create project");
  return res.json();
}

export async function startExploration(
  projectName: string,
  prompt: string,
  mode: "explore" | "learn",
): Promise<{ exploration_id: string; status: string }> {
  const res = await fetch(`${BASE}/projects/${projectName}/explore`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt, mode }),
  });
  if (!res.ok) throw new Error("Failed to start exploration");
  return res.json();
}

export async function fetchFindings(
  projectName: string,
  params?: { category?: string; query?: string },
): Promise<Finding[]> {
  const url = new URL(`${BASE}/projects/${projectName}/findings`, window.location.origin);
  if (params?.category) url.searchParams.set("category", params.category);
  if (params?.query) url.searchParams.set("query", params.query);
  const res = await fetch(url.toString());
  if (!res.ok) throw new Error("Failed to fetch findings");
  return res.json();
}

export async function fetchExplorations(projectName: string): Promise<Exploration[]> {
  const res = await fetch(`${BASE}/projects/${projectName}/explorations`);
  if (!res.ok) throw new Error("Failed to fetch explorations");
  return res.json();
}

// Types
export interface Project {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  settings: Record<string, unknown>;
}

export interface Finding {
  id: string;
  exploration_id: string;
  project_id: string;
  category: string;
  title: string;
  content: Record<string, unknown>;
  confidence: number;
  provenance: { url: string; query: string }[];
  extraction_model: string;
  created_at: string;
  tags: string[];
}

export interface Exploration {
  id: string;
  project_id: string;
  prompt: string;
  mode: string;
  status: string;
  finding_count: number;
  created_at: string;
}
```

- [ ] **Step 2: Create command parser**

`frontend/src/lib/parseCommand.ts`:
```typescript
export interface ParsedCommand {
  mode: "explore" | "learn";
  prompt: string;
}

export function parseCommand(input: string): ParsedCommand | null {
  const trimmed = input.trim();

  const exploreMatch = trimmed.match(/^explore\s+["'](.+)["']$/i)
    || trimmed.match(/^explore\s+(.+)$/i);
  if (exploreMatch) {
    return { mode: "explore", prompt: exploreMatch[1] };
  }

  const learnMatch = trimmed.match(/^learn\s+["'](.+)["']$/i)
    || trimmed.match(/^learn\s+(.+)$/i);
  if (learnMatch) {
    return { mode: "learn", prompt: learnMatch[1] };
  }

  return null;
}
```

- [ ] **Step 3: Create useProjects hook**

`frontend/src/hooks/useProjects.ts`:
```typescript
import { useState, useEffect, useCallback } from "react";
import { fetchProjects, createProject, type Project } from "../lib/api";

export function useProjects() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setProjects(await fetchProjects());
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const create = useCallback(async (name: string, description?: string) => {
    const project = await createProject(name, description);
    setProjects((prev) => [...prev, project]);
    return project;
  }, []);

  return { projects, loading, create, reload: load };
}
```

- [ ] **Step 4: Create useFindings hook**

`frontend/src/hooks/useFindings.ts`:
```typescript
import { useState, useCallback } from "react";
import { fetchFindings, type Finding } from "../lib/api";

export function useFindings(projectName: string | null) {
  const [findings, setFindings] = useState<Finding[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (params?: { category?: string; query?: string }) => {
    if (!projectName) return;
    setLoading(true);
    try {
      setFindings(await fetchFindings(projectName, params));
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, [projectName]);

  return { findings, loading, load };
}
```

- [ ] **Step 5: Create useWebSocket hook**

`frontend/src/hooks/useWebSocket.ts`:
```typescript
import { useEffect, useRef, useState, useCallback } from "react";
import type { Finding } from "../lib/api";

interface WsMessage {
  type: "progress" | "finding" | "done";
  status?: string;
  data?: Finding;
  exploration_id?: string;
  finding_count?: number;
}

export function useWebSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [liveFindings, setLiveFindings] = useState<Finding[]>([]);
  const [done, setDone] = useState(false);

  const connect = useCallback((explorationId: string) => {
    // Reset state
    setStatus(null);
    setLiveFindings([]);
    setDone(false);

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${window.location.host}/ws/explore/${explorationId}`);
    wsRef.current = ws;

    ws.onmessage = (event) => {
      const msg: WsMessage = JSON.parse(event.data);
      if (msg.type === "progress") {
        setStatus(msg.status ?? null);
      } else if (msg.type === "finding" && msg.data) {
        setLiveFindings((prev) => [...prev, msg.data!]);
      } else if (msg.type === "done") {
        setDone(true);
        setStatus("complete");
      }
    };

    ws.onerror = () => setStatus("error");
    ws.onclose = () => {};
  }, []);

  const disconnect = useCallback(() => {
    wsRef.current?.close();
    wsRef.current = null;
  }, []);

  useEffect(() => {
    return () => { wsRef.current?.close(); };
  }, []);

  return { connect, disconnect, status, liveFindings, done };
}
```

- [ ] **Step 6: Commit**

```bash
git add frontend/src/lib/ frontend/src/hooks/
git commit -m "feat: add API client, command parser, and React hooks"
```

---

### Task 5: Frontend — Console component

**Files:**
- Create: `frontend/src/components/Console.tsx`

- [ ] **Step 1: Implement Console component**

`frontend/src/components/Console.tsx`:
```tsx
import { useState, useRef, useEffect, useCallback } from "react";

interface ConsoleLine {
  type: "input" | "output" | "status" | "error";
  text: string;
}

interface ConsoleProps {
  onCommand: (input: string) => void;
  status: string | null;
  disabled: boolean;
}

export default function Console({ onCommand, status, disabled }: ConsoleProps) {
  const [lines, setLines] = useState<ConsoleLine[]>([
    { type: "output", text: 'Welcome to Delapan. Type explore "subject" or learn "subject" to begin.' },
  ]);
  const [input, setInput] = useState("");
  const [history, setHistory] = useState<string[]>([]);
  const [historyIndex, setHistoryIndex] = useState(-1);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Auto-scroll
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [lines]);

  // Show status updates as lines
  useEffect(() => {
    if (status) {
      setLines((prev) => [...prev, { type: "status", text: `[${status}]` }]);
    }
  }, [status]);

  const addLine = useCallback((line: ConsoleLine) => {
    setLines((prev) => [...prev, line]);
  }, []);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || disabled) return;

    addLine({ type: "input", text: `> ${input}` });
    setHistory((prev) => [input, ...prev]);
    setHistoryIndex(-1);
    onCommand(input);
    setInput("");
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowUp") {
      e.preventDefault();
      if (historyIndex < history.length - 1) {
        const next = historyIndex + 1;
        setHistoryIndex(next);
        setInput(history[next]);
      }
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      if (historyIndex > 0) {
        const next = historyIndex - 1;
        setHistoryIndex(next);
        setInput(history[next]);
      } else {
        setHistoryIndex(-1);
        setInput("");
      }
    }
  };

  return (
    <div
      className="flex flex-col h-full bg-bg border border-[var(--border)] rounded-lg overflow-hidden font-mono text-sm"
      onClick={() => inputRef.current?.focus()}
    >
      <div className="px-3 py-2 border-b border-[var(--border)] text-[var(--text-muted)] text-xs uppercase tracking-wider">
        Console
      </div>
      <div className="flex-1 overflow-y-auto p-3 space-y-1">
        {lines.map((line, i) => (
          <div
            key={i}
            className={
              line.type === "input" ? "text-neon" :
              line.type === "status" ? "text-neon-muted" :
              line.type === "error" ? "text-red-400" :
              "text-[var(--text-muted)]"
            }
          >
            {line.text}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
      <form onSubmit={handleSubmit} className="flex items-center border-t border-[var(--border)] px-3 py-2">
        <span className="text-neon mr-2">&gt;</span>
        <input
          ref={inputRef}
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          className="flex-1 bg-transparent text-neon outline-none placeholder:text-[var(--text-muted)]"
          placeholder={disabled ? "Running..." : 'explore "subject" or learn "subject"'}
          autoFocus
        />
      </form>
    </div>
  );
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/Console.tsx
git commit -m "feat: add Console component with command input and history"
```

---

### Task 6: Frontend — FindingCard, CategoryBadge, LiveResults, KBBrowser

**Files:**
- Create: `frontend/src/components/CategoryBadge.tsx`
- Create: `frontend/src/components/FindingCard.tsx`
- Create: `frontend/src/components/LiveResults.tsx`
- Create: `frontend/src/components/KBBrowser.tsx`

- [ ] **Step 1: Create CategoryBadge**

`frontend/src/components/CategoryBadge.tsx`:
```tsx
export default function CategoryBadge({ category }: { category: string }) {
  return (
    <span className="inline-block px-2 py-0.5 text-xs font-mono font-medium bg-neon/10 text-neon border border-neon/20 rounded">
      {category}
    </span>
  );
}
```

- [ ] **Step 2: Create FindingCard**

`frontend/src/components/FindingCard.tsx`:
```tsx
import { useState } from "react";
import type { Finding } from "../lib/api";
import CategoryBadge from "./CategoryBadge";

export default function FindingCard({ finding }: { finding: Finding }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div
      className="bg-surface border border-[var(--border)] rounded-lg p-3 cursor-pointer hover:border-neon/40 transition-colors"
      onClick={() => setExpanded(!expanded)}
    >
      <div className="flex items-start justify-between gap-2 mb-2">
        <CategoryBadge category={finding.category} />
        <span className="text-xs text-[var(--text-muted)] font-mono">
          {(finding.confidence * 100).toFixed(0)}%
        </span>
      </div>
      <h4 className="text-sm font-medium text-[var(--text)] mb-1 line-clamp-2">{finding.title}</h4>
      {finding.provenance.length > 0 && (
        <a
          href={finding.provenance[0].url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-xs text-neon-muted hover:text-neon truncate block"
          onClick={(e) => e.stopPropagation()}
        >
          {new URL(finding.provenance[0].url).hostname}
        </a>
      )}
      {expanded && (
        <pre className="mt-3 p-2 bg-bg rounded text-xs text-[var(--text-muted)] overflow-x-auto font-mono">
          {JSON.stringify(finding.content, null, 2)}
        </pre>
      )}
    </div>
  );
}
```

- [ ] **Step 3: Create LiveResults**

`frontend/src/components/LiveResults.tsx`:
```tsx
import type { Finding } from "../lib/api";
import FindingCard from "./FindingCard";

interface LiveResultsProps {
  findings: Finding[];
  status: string | null;
}

export default function LiveResults({ findings, status }: LiveResultsProps) {
  return (
    <div className="flex flex-col h-full border border-[var(--border)] rounded-lg overflow-hidden">
      <div className="px-3 py-2 border-b border-[var(--border)] text-[var(--text-muted)] text-xs uppercase tracking-wider flex items-center justify-between">
        <span>Live Results</span>
        {status && status !== "complete" && (
          <span className="text-neon animate-pulse">{status}...</span>
        )}
      </div>
      <div className="flex-1 overflow-y-auto p-3 space-y-2">
        {findings.length === 0 && !status && (
          <p className="text-[var(--text-muted)] text-sm text-center mt-8">
            Run an exploration to see results here
          </p>
        )}
        {findings.map((f) => (
          <FindingCard key={f.id} finding={f} />
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Create KBBrowser**

`frontend/src/components/KBBrowser.tsx`:
```tsx
import { useState, useEffect } from "react";
import type { Finding } from "../lib/api";
import { useFindings } from "../hooks/useFindings";
import FindingCard from "./FindingCard";

interface KBBrowserProps {
  projectName: string | null;
  refreshTrigger: number;
}

export default function KBBrowser({ projectName, refreshTrigger }: KBBrowserProps) {
  const { findings, loading, load } = useFindings(projectName);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  useEffect(() => {
    load();
  }, [load, refreshTrigger]);

  const handleSearch = () => {
    load({
      category: categoryFilter || undefined,
      query: searchQuery || undefined,
    });
  };

  const categories = [...new Set(findings.map((f) => f.category))];

  return (
    <div className="border border-[var(--border)] rounded-lg overflow-hidden">
      <div className="px-3 py-2 border-b border-[var(--border)] flex items-center gap-3">
        <span className="text-[var(--text-muted)] text-xs uppercase tracking-wider">Knowledge Base</span>
        <span className="text-xs text-neon-muted font-mono">{findings.length} findings</span>
        <div className="flex-1" />
        <select
          value={categoryFilter}
          onChange={(e) => { setCategoryFilter(e.target.value); }}
          className="bg-surface border border-[var(--border)] rounded px-2 py-1 text-xs text-[var(--text)] font-mono"
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSearch()}
          placeholder="Search findings..."
          className="bg-surface border border-[var(--border)] rounded px-2 py-1 text-xs text-[var(--text)] font-mono w-48 placeholder:text-[var(--text-muted)]"
        />
        <button
          onClick={handleSearch}
          className="px-2 py-1 text-xs bg-neon/10 text-neon border border-neon/20 rounded hover:bg-neon/20 font-mono"
        >
          Filter
        </button>
      </div>
      <div className="p-3 max-h-80 overflow-y-auto">
        {loading && <p className="text-neon-muted text-sm animate-pulse">Loading...</p>}
        {!loading && findings.length === 0 && (
          <p className="text-[var(--text-muted)] text-sm text-center py-4">No findings yet</p>
        )}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2">
          {findings.map((f) => (
            <FindingCard key={f.id} finding={f} />
          ))}
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/CategoryBadge.tsx frontend/src/components/FindingCard.tsx frontend/src/components/LiveResults.tsx frontend/src/components/KBBrowser.tsx
git commit -m "feat: add FindingCard, LiveResults, and KBBrowser components"
```

---

### Task 7: Frontend — TopBar and App assembly

**Files:**
- Create: `frontend/src/components/TopBar.tsx`
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: Create TopBar**

`frontend/src/components/TopBar.tsx`:
```tsx
import { useProjects } from "../hooks/useProjects";
import { useState } from "react";

interface TopBarProps {
  selectedProject: string | null;
  onSelectProject: (name: string) => void;
}

export default function TopBar({ selectedProject, onSelectProject }: TopBarProps) {
  const { projects, create } = useProjects();
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");

  const handleCreate = async () => {
    if (!newName.trim()) return;
    const project = await create(newName.trim());
    onSelectProject(project.name);
    setNewName("");
    setShowCreate(false);
  };

  return (
    <div className="flex items-center gap-4 px-4 py-3 border-b border-[var(--border)]">
      <h1 className="text-neon font-mono font-bold text-lg tracking-wider">DELAPAN</h1>
      <div className="flex items-center gap-2">
        <select
          value={selectedProject ?? ""}
          onChange={(e) => onSelectProject(e.target.value)}
          className="bg-surface border border-[var(--border)] rounded px-3 py-1.5 text-sm text-[var(--text)] font-mono"
        >
          <option value="" disabled>Select project...</option>
          {projects.map((p) => (
            <option key={p.id} value={p.name}>{p.name}</option>
          ))}
        </select>
        {!showCreate ? (
          <button
            onClick={() => setShowCreate(true)}
            className="px-2 py-1.5 text-xs bg-neon/10 text-neon border border-neon/20 rounded hover:bg-neon/20 font-mono"
          >
            + New
          </button>
        ) : (
          <div className="flex items-center gap-1">
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleCreate()}
              placeholder="project-name"
              className="bg-surface border border-[var(--border)] rounded px-2 py-1.5 text-xs text-[var(--text)] font-mono w-40"
              autoFocus
            />
            <button onClick={handleCreate} className="px-2 py-1.5 text-xs bg-neon/10 text-neon border border-neon/20 rounded hover:bg-neon/20 font-mono">Go</button>
            <button onClick={() => setShowCreate(false)} className="px-2 py-1.5 text-xs text-[var(--text-muted)] font-mono">x</button>
          </div>
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Assemble App.tsx**

Replace `frontend/src/App.tsx` with:

```tsx
import { useState, useCallback } from "react";
import TopBar from "./components/TopBar";
import Console from "./components/Console";
import LiveResults from "./components/LiveResults";
import KBBrowser from "./components/KBBrowser";
import { useWebSocket } from "./hooks/useWebSocket";
import { startExploration } from "./lib/api";
import { parseCommand } from "./lib/parseCommand";

export default function App() {
  const [project, setProject] = useState<string | null>(
    localStorage.getItem("delapan-project"),
  );
  const [running, setRunning] = useState(false);
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const { connect, status, liveFindings, done } = useWebSocket();

  const handleSelectProject = useCallback((name: string) => {
    setProject(name);
    localStorage.setItem("delapan-project", name);
  }, []);

  const handleCommand = useCallback(async (input: string) => {
    if (!project) return;

    const parsed = parseCommand(input);
    if (!parsed) return;

    setRunning(true);
    try {
      const { exploration_id } = await startExploration(project, parsed.prompt, parsed.mode);
      connect(exploration_id);
    } catch {
      setRunning(false);
    }
  }, [project, connect]);

  // When exploration completes, refresh KB and unlock console
  if (done && running) {
    setRunning(false);
    setRefreshTrigger((n) => n + 1);
  }

  return (
    <div className="min-h-screen bg-bg text-[var(--text)] flex flex-col">
      <TopBar selectedProject={project} onSelectProject={handleSelectProject} />

      <div className="flex-1 grid grid-cols-2 gap-3 p-3" style={{ minHeight: "50vh" }}>
        <Console onCommand={handleCommand} status={status} disabled={running || !project} />
        <LiveResults findings={liveFindings} status={status} />
      </div>

      <div className="px-3 pb-3">
        <KBBrowser projectName={project} refreshTrigger={refreshTrigger} />
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Verify the app runs**

```bash
cd frontend && npm run dev
```

Open http://localhost:5173 — should show the full Neon Noir dashboard with TopBar, Console, Live Results, and KB Browser panels.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/TopBar.tsx frontend/src/App.tsx
git commit -m "feat: assemble dashboard with TopBar, Console, LiveResults, KBBrowser"
```

---

### Task 8: Add .gitignore entries and update CLAUDE.md

**Files:**
- Create: `frontend/.gitignore`
- Modify: `.gitignore` (root, if exists)
- Modify: `CLAUDE.md`

- [ ] **Step 1: Create frontend .gitignore**

`frontend/.gitignore`:
```
node_modules
dist
.vite
```

- [ ] **Step 2: Add .superpowers to root .gitignore**

If `.gitignore` exists at repo root, add `.superpowers/` to it. If not, create it:

```
.superpowers/
```

- [ ] **Step 3: Update CLAUDE.md with frontend commands**

Add to `CLAUDE.md` after the backend commands section:

```markdown
### Frontend
```bash
# Install frontend
cd frontend && npm install

# Run dev server (proxies API to backend on :8000)
cd frontend && npm run dev

# Build for production
cd frontend && npm run build
```
```

- [ ] **Step 4: Commit**

```bash
git add frontend/.gitignore .gitignore CLAUDE.md
git commit -m "chore: add gitignore entries and update CLAUDE.md with frontend commands"
```
