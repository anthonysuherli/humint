from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.store.project_store import ProjectStore

router = APIRouter(prefix="/projects", tags=["projects"])

_store: ProjectStore | None = None


def get_store() -> ProjectStore:
    global _store
    if _store is None:
        _store = ProjectStore()
    return _store


class CreateProjectRequest(BaseModel):
    name: str
    description: str | None = None


@router.post("", status_code=201)
def create_project(req: CreateProjectRequest):
    try:
        project = get_store().create_project(req.name, req.description)
        return project.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("")
def list_projects():
    return [p.model_dump() for p in get_store().list_projects()]


@router.get("/{name}")
def get_project(name: str):
    try:
        project = get_store().get_project(name)
        return project.model_dump()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{name}' not found")
