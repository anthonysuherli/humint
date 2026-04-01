from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers.investigate import router as investigate_router

app = FastAPI(title="DD Scraper", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(investigate_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
