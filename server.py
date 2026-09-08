"""
Jobs Dashboard FastAPI Server.
Exposes REST APIs and serves the consolidated central command dashboard.
"""

import logging
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Query, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from .config import config
from .service import DashboardDataService

# Shared ecosystem imports
import sys
_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))
from shared.system_mode import get_global_system_mode, set_global_system_mode

logger = logging.getLogger("DashboardServer")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

app = FastAPI(title="Job Application Ecosystem — Central Command API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

service = DashboardDataService()
static_dir = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = static_dir / "index.html"
    return HTMLResponse(content=index_file.read_text(encoding="utf-8"))


@app.get("/api/stats")
async def get_stats():
    return service.get_summary_stats()


@app.get("/api/jobs")
async def get_jobs(limit: int = 50, decision: Optional[str] = None):
    return service.get_jobs(limit=limit, decision=decision)


@app.get("/api/contacts")
async def get_contacts(limit: int = 50):
    return service.get_contacts(limit=limit)


@app.get("/api/tailored-resumes")
async def get_tailored_resumes(limit: int = 50):
    return service.get_tailored_resumes(limit=limit)


@app.get("/api/cold-drafts")
async def get_cold_drafts(limit: int = 50):
    return service.get_cold_drafts(limit=limit)


@app.get("/api/application-tasks")
async def get_application_tasks(limit: int = 50):
    return service.get_application_tasks(limit=limit)


@app.get("/api/mode")
async def get_mode():
    return {"mode": get_global_system_mode()}


from pydantic import BaseModel

class ModePayload(BaseModel):
    mode: str

@app.post("/api/mode")
async def update_mode(payload: Optional[ModePayload] = None, mode: Optional[str] = None):
    target_mode = (payload.mode if payload else mode or "dev").lower().strip()
    if target_mode not in ["dev", "prod"]:
        target_mode = "dev"
    success = set_global_system_mode(target_mode)
    return {"status": "success" if success else "error", "mode": get_global_system_mode()}


def start():
    logger.info("Starting Jobs Dashboard server on http://%s:%d", config.host, config.port)
    uvicorn.run(app, host=config.host, port=config.port)


if __name__ == "__main__":
    start()
