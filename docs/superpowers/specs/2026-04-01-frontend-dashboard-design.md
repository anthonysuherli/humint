# Frontend Dashboard Design

**Date:** 2026-04-01
**Status:** Approved
**Branch:** dev

## Overview

A React + Vite + Tailwind web app for the Delapan knowledge base. Features a console-driven dashboard with two search modes (explore and learn), real-time streaming results, and a persistent KB browser. Theme: Neon Noir (dark charcoal, neon green accents).

## Layout

Three-panel single-page layout:

```
┌──────────────────────────────────────────────┐
│  DELAPAN  [project-selector ▼]               │
├──────────────────────────────────────────────┤
│                    │                          │
│   CONSOLE          │   LIVE RESULTS           │
│   > explore ...    │   [Finding 1]            │
│   > learn ...      │   [Finding 2]            │
│   [command input]  │   [Finding 3]            │
│                    │                          │
├──────────────────────────────────────────────┤
│  KNOWLEDGE BASE BROWSER                      │
│  [category filter] [search]                  │
│  ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐            │
│  │find │ │find │ │find │ │find │             │
│  └─────┘ └─────┘ └─────┘ └─────┘            │
└──────────────────────────────────────────────┘
```

### Top Bar
- App name "DELAPAN" in monospace
- Project selector dropdown (lists projects from API, remembers last-used in localStorage)

### Console Panel (left)
- Terminal-style UI: dark background, neon green monospace text
- Command prompt `>` with text input
- Accepts two commands: `explore "subject"` and `learn "subject"`
- Command history (up/down arrow)
- Shows progress output inline as exploration runs (planning, searching, crawling, extracting, complete)
- Scrollable output area above the input

### Live Results Panel (right)
- Shows findings streaming in real-time during an active exploration
- Each finding rendered as a compact card: category badge, title, confidence bar, source URL
- Cards animate in as they arrive
- Empty state: "Run an exploration to see results here"
- Clears on each new exploration

### KB Browser (bottom)
- Shows all accumulated findings for the selected project
- Filter bar: category dropdown, text search input
- Findings displayed as a grid of cards
- Each card: category badge, title, confidence, provenance link(s)
- Click card to expand and see full content dict
- Refreshes after each exploration completes

## Search Modes

### Explore Mode
Discovers entities and relationships — who, what, where. The LLM planner receives a system prompt emphasizing entity discovery, relationship mapping, and factual data extraction.

### Learn Mode
Understands concepts and mechanisms — how, why. The LLM planner receives a system prompt emphasizing explanations, definitions, processes, and conceptual understanding.

Both use the identical pipeline (plan → search → crawl → extract → merge → persist). Only the planner's system prompt differs.

## Theme: Neon Noir

```
Background:       #0a0a0a
Surface:          #1a1a1a
Border:           #39ff1433
Text primary:     #e0e0e0
Text console:     #39ff14
Accent:           #39ff14
Accent muted:     #39ff1488
Category badge:   #39ff14 bg with #0a0a0a text
Confidence bar:   #39ff14 (filled), #1a1a1a (track)
Input bg:         #111111
Scrollbar:        #39ff1444
```

Fonts: `JetBrains Mono` for console, `Inter` for KB browser and UI chrome.

## Backend Changes

### New: Exploration mode field
- Add `mode: str = "explore"` to `Exploration` model (values: `explore` | `learn`)
- Add `mode` field to `POST /projects/{name}/explore` request body
- Pass mode through ExplorationEngine to PlannerService

### New: Mode-specific planner prompts
- `PlannerService.plan(prompt, mode)` selects system prompt based on mode
- Explore prompt: emphasizes entity discovery, relationships, factual data
- Learn prompt: emphasizes explanations, concepts, mechanisms, definitions

### New: WebSocket for real-time streaming
- `WS /ws/explore/{exploration_id}` endpoint
- Streams JSON messages: `{"type": "progress", "status": "searching"}` and `{"type": "finding", "data": {...}}`
- ExplorationEngine emits findings as they're extracted (before merge), then emits merged results at the end

### Updated: Explore endpoint returns exploration ID
- `POST /projects/{name}/explore` returns `{"exploration_id": "abc123", "status": "started"}`
- Client connects to WebSocket with returned ID to stream results

## API Contract

```
POST /projects/{name}/explore
  Body: {"prompt": "...", "mode": "explore"|"learn"}
  Returns: {"exploration_id": "abc123", "status": "started"}

WS /ws/explore/{exploration_id}
  Server sends:
    {"type": "progress", "status": "planning"|"searching"|"crawling"|"extracting"|"merging"|"complete"}
    {"type": "finding", "data": {finding object}}
    {"type": "done", "exploration_id": "...", "finding_count": N}

GET /projects — list projects
POST /projects — create project
GET /projects/{name}/findings?category=X&query=Y — query KB
GET /projects/{name}/explorations — list explorations
```

## Frontend Structure

```
frontend/
  index.html
  src/
    main.tsx
    App.tsx
    components/
      TopBar.tsx              # App header + project selector
      Console.tsx             # Terminal-style command input + output
      LiveResults.tsx         # Streaming findings panel
      KBBrowser.tsx           # Knowledge base browser with filters
      FindingCard.tsx         # Reusable finding card component
      CategoryBadge.tsx       # Category label component
    hooks/
      useWebSocket.ts         # WebSocket connection + message handling
      useProjects.ts          # Project CRUD API calls
      useFindings.ts          # Findings query API calls
    lib/
      api.ts                  # HTTP client (fetch wrapper)
      parseCommand.ts         # Parse console input into mode + prompt
    styles/
      theme.css               # Neon Noir CSS variables
  vite.config.ts
  tailwind.config.ts
  package.json
  tsconfig.json
```

## Behavior Flow

1. User selects project from dropdown (or creates one)
2. KB browser loads existing findings for project
3. User types `explore "Anduril funding"` in console
4. Console shows `> explore "Anduril funding"` and begins progress output
5. Frontend POSTs to `/projects/{name}/explore` with `{prompt, mode: "explore"}`
6. Frontend connects to `WS /ws/explore/{exploration_id}`
7. Progress messages appear in console: `[planning] [searching] [crawling] [extracting]`
8. Findings stream into Live Results panel as cards
9. On `done` message, KB browser refreshes to include new findings
10. Console shows `Complete. 12 findings saved.`
