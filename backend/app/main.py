from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import projects, explorations, findings

app = FastAPI(title="Delapan", version="0.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(explorations.router)
app.include_router(findings.router)


@app.get("/health")
async def health():
    return {"status": "ok"}


