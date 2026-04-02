from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

from app.store.project_store import ProjectStore

router = APIRouter(prefix="/projects/{project_name}", tags=["explorations"])

_store: ProjectStore | None = None


def get_store() -> ProjectStore:
    global _store
    if _store is None:
        _store = ProjectStore()
    return _store


class ExploreRequest(BaseModel):
    prompt: str


@router.post("/explore", status_code=202)
async def explore(project_name: str, req: ExploreRequest, background_tasks: BackgroundTasks):
    store = get_store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")

    from app.engine.exploration import ExplorationEngine
    engine = ExplorationEngine(store=store)

    async def _run():
        await engine.run(project_name, req.prompt)

    background_tasks.add_task(_run)
    return {"status": "started", "prompt": req.prompt}


@router.get("/explorations")
def list_explorations(project_name: str):
    store = get_store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")
    return [e.model_dump() for e in store.list_explorations(project_name)]


@router.get("/explorations/{exploration_id}")
def get_exploration(project_name: str, exploration_id: str):
    store = get_store()
    try:
        return store.get_exploration(project_name, exploration_id).model_dump()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Exploration not found")
