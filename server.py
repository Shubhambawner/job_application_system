import logging
from pathlib import Path
from typing import Dict, Any, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from launch_browser import is_port_open, launch_browser, get_browser_status
from src.credential_manager import CredentialManager
from src.file_store import LayeredFileStore
from src.mcp_server import mcp
from src.memory_manager import MemoryManager
from src.supabase_db import SupabaseJobDatabase
from src.task_queue import task_queue

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = BASE_DIR / "artifacts"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
SCREENSHOTS_DIR = BASE_DIR / "screenshots"
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

db = SupabaseJobDatabase()
file_store = LayeredFileStore(base_dir=ARTIFACTS_DIR)
cred_mgr = CredentialManager()
mem_mgr = MemoryManager()

app = FastAPI(
    title="Autonomous Job Application Command Center & MCP Server",
    description="Unified API, Dashboard, and MCP server for autonomous job applications."
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static artifacts and screenshots
app.mount("/artifacts", StaticFiles(directory=str(ARTIFACTS_DIR)), name="artifacts")
app.mount("/screenshots", StaticFiles(directory=str(SCREENSHOTS_DIR)), name="screenshots")

# Mount MCP SSE application for remote MCP client agents
app.mount("/sse", mcp.sse_app())


class ApplyRequest(BaseModel):
    url: str
    mode: str = "test"  # "test" or "real"
    profile_override: Optional[Dict[str, Any]] = None
    resume_url: Optional[str] = None


@app.get("/api/tasks")
def get_tasks(
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=10, ge=1, le=100, description="Items per page"),
    status: Optional[str] = Query(default=None, description="Optional status filter")
):
    """Returns paginated, partial-detail task list along with aggregate stats and worker status."""
    rows, total = db.get_tasks_paginated(page=page, page_size=page_size, status=status)
    stats = db.get_aggregate_stats()
    total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
    active_task = task_queue.get_active_task()

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
        "stats": stats,
        "active_task": active_task or {"running": False, "job_url": "", "started_at": ""},
        "browser_port_open": is_port_open(9222),
        "browsers": get_browser_status(),
        "tasks": rows
    }


@app.get("/api/browsers")
def get_browsers():
    """Returns the live status of all dedicated agent browser instances."""
    return get_browser_status()


@app.get("/api/queue")
def get_queue():
    """Returns real-time queue status from Supabase task_queue."""
    return {
        "metrics": db.get_queue_metrics(),
        "active_worker_task": task_queue.get_active_task(),
        "capacity_available": not (task_queue.get_active_task() and task_queue.get_active_task().get("running")),
        "browser_port_open": is_port_open(9222)
    }


@app.get("/api/tasks/{task_id}")
def get_task_detail(task_id: str):
    """Returns full available details for a specific task including its layered artifacts."""
    task = db.get_task_detail(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    active = task_queue.get_active_task()
    if active and active.get("task_id") == task_id:
        task["active_running"] = True
    return task


@app.get("/api/tasks/{task_id}/artifacts/{filename:path}")
def get_task_artifact_file(task_id: str, filename: str):
    """Serves a specific layered artifact file belonging to a task."""
    file_path = file_store.get_artifact_path(task_id, filename)
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Artifact file not found.")
    return FileResponse(str(file_path))


@app.get("/api/credentials")
def get_credentials():
    return cred_mgr.data


@app.get("/api/memory/{portal}")
def get_portal_memory(portal: str):
    content = mem_mgr.get_playbook(portal)
    return {"portal": portal, "content": content}


@app.post("/api/apply")
def trigger_apply(req: ApplyRequest):
    """Asynchronously enqueues a job application. Returns immediately with task_id."""
    active = task_queue.get_active_task()
    if active and active.get("running"):
        # We can either reject or queue it up. Our queue supports queuing!
        pass

    task_id = task_queue.enqueue(
        job_url=req.url,
        mode=req.mode,
        profile_override=req.profile_override,
        resume_url=req.resume_url
    )
    return {
        "status": "QUEUED",
        "task_id": task_id,
        "job_url": req.url,
        "mode": req.mode,
        "queue_position": task_queue.get_queue_size()
    }


@app.get("/", response_class=HTMLResponse)
def index():
    html_file = BASE_DIR / "static" / "dashboard.html"
    if html_file.exists():
        return HTMLResponse(html_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Autonomous Job Application Dashboard Loading...</h1>")


if __name__ == "__main__":
    import uvicorn
    print("\n" + "=" * 60)
    print("  Autonomous Job Application Command Center & MCP Server")
    print("  Dashboard: http://127.0.0.1:8000")
    print("  MCP SSE:   http://127.0.0.1:8000/sse")
    print("=" * 60 + "\n")
    uvicorn.run(app, host="127.0.0.1", port=8000)
