from fastapi import APIRouter, HTTPException, Query

from app.store.project_store import ProjectStore

router = APIRouter(prefix="/projects/{project_name}", tags=["findings"])

_store: ProjectStore | None = None


def get_store() -> ProjectStore:
    global _store
    if _store is None:
        _store = ProjectStore()
    return _store


@router.get("/findings")
def list_findings(
    project_name: str,
    category: str | None = Query(None),
    query: str | None = Query(None),
    tags: list[str] | None = Query(None),
):
    store = get_store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")
    findings = store.search_findings(project_name, query=query, category=category, tags=tags)
    return [f.model_dump() for f in findings]


@router.get("/findings/{finding_id}")
def get_finding(project_name: str, finding_id: str):
    store = get_store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Project '{project_name}' not found")
    all_findings = store.search_findings(project_name)
    for f in all_findings:
        if f.id == finding_id:
            return f.model_dump()
    raise HTTPException(status_code=404, detail="Finding not found")
