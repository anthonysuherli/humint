import uuid
import asyncio
import time
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.schemas.investigation import InvestigateRequest, InvestigateResponse, CompanyInvestigateRequest
from app.services.orchestrator import Orchestrator
from app.services.company_orchestrator import CompanyOrchestrator

logger = logging.getLogger(__name__)
router = APIRouter()

# In-memory store for prototype
investigations: dict[str, dict] = {}
investigation_progress: dict[str, list[dict]] = {}

from pathlib import Path

_template_dir = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(_template_dir))


async def run_investigation(investigation_id: str, company: str, persons: list[str]):
    investigations[investigation_id]["status"] = "running"
    progress_events = investigation_progress.setdefault(investigation_id, [])

    async def on_progress(facet: str, status: str):
        progress_events.append({"facet": facet, "status": status})

    start = time.time()
    try:
        logger.warning(f"Investigation {investigation_id} starting for {company}")
        orchestrator = Orchestrator()
        findings = await orchestrator.run(company, persons, on_progress)
        logger.warning(f"Investigation {investigation_id} got {len(findings)} findings in {time.time()-start:.1f}s")
        result = orchestrator.assemble(company, persons, findings)
        result["id"] = investigation_id
        result["status"] = "complete"
        result["metadata"]["duration_seconds"] = round(time.time() - start, 1)
        investigations[investigation_id] = result
    except Exception as e:
        logger.error(f"Investigation {investigation_id} failed: {e}", exc_info=True)
        investigations[investigation_id]["status"] = "failed"
        investigations[investigation_id]["error"] = str(e)

    progress_events.append({"status": "complete"})


async def run_company_investigation(investigation_id: str, company: str):
    investigations[investigation_id]["status"] = "running"
    progress_events = investigation_progress.setdefault(investigation_id, [])

    async def on_progress(facet: str, status: str):
        progress_events.append({"facet": facet, "status": status})

    start = time.time()
    try:
        logger.warning(f"Company investigation {investigation_id} starting for {company}")
        orchestrator = CompanyOrchestrator()
        findings = await orchestrator.run(company, on_progress)
        logger.warning(f"Company investigation {investigation_id} got {len(findings)} findings in {time.time()-start:.1f}s")
        result = orchestrator.assemble(company, findings)
        result["id"] = investigation_id
        result["status"] = "complete"
        result["metadata"]["duration_seconds"] = round(time.time() - start, 1)
        investigations[investigation_id] = result
    except Exception as e:
        logger.error(f"Company investigation {investigation_id} failed: {e}", exc_info=True)
        investigations[investigation_id]["status"] = "failed"
        investigations[investigation_id]["error"] = str(e)

    progress_events.append({"status": "complete"})


@router.post("/investigate/company", response_model=InvestigateResponse)
async def create_company_investigation(req: CompanyInvestigateRequest):
    investigation_id = str(uuid.uuid4())
    investigations[investigation_id] = {
        "id": investigation_id,
        "status": "pending",
        "company_name": req.company,
    }
    asyncio.create_task(run_company_investigation(investigation_id, req.company))
    return InvestigateResponse(investigation_id=investigation_id, status="pending")


@router.post("/investigate", response_model=InvestigateResponse)
async def create_investigation(req: InvestigateRequest):
    investigation_id = str(uuid.uuid4())
    investigations[investigation_id] = {
        "id": investigation_id,
        "status": "pending",
        "company_name": req.company,
        "person_names": req.persons,
    }
    asyncio.create_task(run_investigation(investigation_id, req.company, req.persons))
    return InvestigateResponse(investigation_id=investigation_id, status="pending")


@router.get("/investigate/{investigation_id}")
async def get_investigation(investigation_id: str):
    if investigation_id not in investigations:
        raise HTTPException(status_code=404, detail="Investigation not found")
    return investigations[investigation_id]


@router.websocket("/ws/investigate/{investigation_id}")
async def ws_investigation(websocket: WebSocket, investigation_id: str):
    await websocket.accept()
    seen = 0
    try:
        while True:
            events = investigation_progress.get(investigation_id, [])
            for event in events[seen:]:
                await websocket.send_json(event)
                seen += 1
                if event.get("status") == "complete" and "facet" not in event:
                    await websocket.close()
                    return
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        pass


@router.get("/investigate/{investigation_id}/report", response_class=HTMLResponse)
async def get_report(request: Request, investigation_id: str):
    if investigation_id not in investigations:
        raise HTTPException(status_code=404, detail="Investigation not found")
    inv = investigations[investigation_id]
    if inv.get("status") != "complete":
        raise HTTPException(status_code=400, detail="Investigation not yet complete")
    return templates.TemplateResponse("report.html", {"request": request, "inv": inv})
