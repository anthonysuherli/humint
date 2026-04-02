import asyncio
import json

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.store.project_store import ProjectStore
from app.engine.exploration import ExplorationEngine
from app.models import Exploration

router = APIRouter(tags=["explorations"])

_store: ProjectStore | None = None
_ws_connections: dict[str, list[WebSocket]] = {}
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

        try:
            result = await engine.run(
                project_name, req.prompt, mode=req.mode,
                on_progress=_on_progress, on_finding=_on_finding,
            )
            done_msg = {"type": "done", "exploration_id": result.id, "finding_count": result.finding_count}
            await _broadcast(exploration_id, done_msg)
        except Exception:
            done_msg = {"type": "done", "exploration_id": exploration_id, "finding_count": 0}
            await _broadcast(exploration_id, done_msg)

    asyncio.create_task(_run())
    return {"exploration_id": exploration_id, "status": "started"}


@router.websocket("/ws/explore/{exploration_id}")
async def ws_explore(websocket: WebSocket, exploration_id: str):
    await websocket.accept()
    if exploration_id not in _ws_connections:
        _ws_connections[exploration_id] = []
    _ws_connections[exploration_id].append(websocket)
    for msg in _ws_messages.get(exploration_id, []):
        await websocket.send_json(msg)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        _ws_connections[exploration_id].remove(websocket)


async def _broadcast(exploration_id: str, msg: dict):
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
