import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.config import config
from launch_browser import is_port_open, launch_browser, get_browser_status
from src.credential_manager import CredentialManager
from src.file_store import LayeredFileStore
from src.mcp_server import mcp
from src.memory_manager import MemoryManager
from src.profile_loader import get_raw_profile_json, save_candidate_profile, load_candidate_profile
from src.supabase_db import SupabaseJobDatabase
from src.task_queue import task_queue

logger = logging.getLogger(__name__)

config.ensure_directories()
BASE_DIR = config.base_dir
ARTIFACTS_DIR = config.artifacts_dir
SCREENSHOTS_DIR = config.screenshots_dir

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
    resume_path: Optional[str] = None
    job_description: Optional[str] = None
    company_description: Optional[str] = None
    engine: Optional[str] = None
    model: Optional[str] = None


def _resolve_task_model(r: Dict[str, Any]) -> str:
    model = r.get("model")
    if not model:
        snap = r.get("profile_snapshot")
        if isinstance(snap, str):
            try:
                snap = json.loads(snap)
            except Exception:
                snap = {}
        if isinstance(snap, dict):
            model = snap.get("_model")
    if not model:
        summary = r.get("summary") or ""
        if summary.startswith("[Model:"):
            model = summary.split("]")[0].replace("[Model:", "").strip()
    if not model:
        # Fallback for historical tasks based on tokens / task ID
        if r.get("thinking_tokens", 0) > 0:
            model = "gemini-3.7-flash-high"
        elif "1788672879888" in str(r.get("id")):
            model = "gemini-3.6-flash-low"
        elif "1788672291550" in str(r.get("id")):
            model = "gemini-3.7-flash-low"
        else:
            model = "gemini-3.6-flash-low"
    return model


def _resolve_task_engine(r: Dict[str, Any], resolved_model: Optional[str] = None) -> str:
    engine = r.get("engine")
    if not engine:
        snap = r.get("profile_snapshot")
        if isinstance(snap, str):
            try:
                snap = json.loads(snap)
            except Exception:
                snap = {}
        if isinstance(snap, dict):
            engine = snap.get("_engine")
    if not engine:
        model = resolved_model or r.get("model") or ""
        engine = "claude" if model.startswith("claude") else "agy"
    return engine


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

    enriched_rows = []
    for row in rows:
        r = dict(row)
        r["model"] = _resolve_task_model(r)
        r["engine"] = _resolve_task_engine(r, r["model"])
        enriched_rows.append(r)

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
        "stats": stats,
        "active_task": active_task or {"running": False, "job_url": "", "started_at": ""},
        "browser_port_open": is_port_open(9222),
        "browsers": get_browser_status(),
        "tasks": enriched_rows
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
    task["model"] = _resolve_task_model(task)
    task["engine"] = _resolve_task_engine(task, task["model"])
    return task


@app.get("/api/tasks/{task_id}/artifacts/{filename:path}")
def get_task_artifact_file(task_id: str, filename: str):
    """Serves a specific layered artifact file belonging to a task, downloading from R2 if not present locally."""
    file_path = file_store.get_artifact_path(task_id, filename)
    if not file_path.exists() or not file_path.is_file():
        if file_store.s3:
            try:
                s3_key = f"{file_store.s3.prefix}/{task_id}/{filename}"
                file_store.s3.download_file(s3_key, file_path)
            except Exception as e:
                logger.debug("Could not fetch artifact from R2: %s", e)
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Artifact file not found.")
    return FileResponse(str(file_path))


@app.get("/api/credentials")
def get_credentials():
    return cred_mgr.data


class ProfileUpdateRequest(BaseModel):
    entries: Optional[List[Dict[str, Any]]] = None
    flat: Optional[Dict[str, Any]] = None


@app.get("/api/profile")
def get_profile():
    """Returns candidate profile entries and flattened key-values from Supabase."""
    entries = get_raw_profile_json().get("entries", [])
    flat = load_candidate_profile()
    return {
        "entries": entries,
        "flat": flat,
        "total_fields": len(flat)
    }


@app.put("/api/profile")
@app.post("/api/profile")
def update_profile(req: ProfileUpdateRequest):
    """Updates candidate profile in Supabase (primary source of truth)."""
    if req.entries is not None:
        saved = save_candidate_profile(req.entries)
    elif req.flat is not None:
        # Merge flat dict into existing entries
        entries = get_raw_profile_json().get("entries", [])
        entry_map = {e["label"]: e for e in entries if "label" in e}
        for k, v in req.flat.items():
            if k in entry_map:
                entry_map[k]["value"] = v
            else:
                entries.append({"label": k, "value": v, "description": "Candidate profile field"})
        saved = save_candidate_profile(entries)
    else:
        raise HTTPException(status_code=400, detail="Must provide 'entries' or 'flat' profile data.")

    updated_entries = get_raw_profile_json().get("entries", [])
    return {
        "status": "SAVED",
        "total_fields": len(updated_entries),
        "profile": updated_entries
    }



class AnswerRequest(BaseModel):
    question: str
    company: Optional[str] = ""
    role: Optional[str] = ""
    max_words: Optional[int] = None


@app.post("/api/answer")
def answer_question(req: AnswerRequest):
    """Answers subjective application questions using candidate ground truth dossier or external QA agent."""
    from src.narrative_copilot import generate_narrative_answer
    answer = generate_narrative_answer(
        question=req.question,
        company=req.company or "",
        role=req.role or "",
        max_words=req.max_words
    )
    return {
        "question": req.question,
        "company": req.company,
        "role": req.role,
        "answer": answer,
        "word_count": len(answer.split())
    }


@app.post("/api/apply")
def trigger_apply(req: ApplyRequest):
    """Asynchronously enqueues a job application. Returns immediately with task_id."""
    profile_data = dict(req.profile_override or {})
    if req.job_description:
        profile_data["job_description"] = req.job_description
    if req.company_description:
        profile_data["company_description"] = req.company_description
    if req.engine:
        profile_data["engine"] = req.engine

    resume = req.resume_path or req.resume_url

    task_id = task_queue.enqueue(
        job_url=req.url,
        mode=req.mode,
        profile_override=profile_data if profile_data else None,
        resume_url=resume,
        model=req.model
    )
    return {
        "status": "QUEUED",
        "task_id": task_id,
        "job_url": req.url,
        "mode": req.mode,
        "engine": req.engine or config.default_engine,
        "queue_position": task_queue.get_queue_size()
    }


# ── Memory System API ─────────────────────────────────────────────────────────

@app.get("/api/memory/portals")
def list_memory_portals():
    """Lists all portals that have memory (playbook or episodes) in the Reflexion memory system."""
    try:
        return {"portals": mem_mgr.list_portals()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/memory/portals/{portal}")
def get_portal_memory(portal: str):
    """Returns the active procedural playbook and recent episodes for a portal."""
    try:
        details = mem_mgr.get_portal_details(portal)
        return details
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/memory/distill/{portal}")
def trigger_distillation(portal: str):
    """Manually triggers autonomous LLM distillation for a portal. Returns updated playbook."""
    result = mem_mgr.distill(portal.lower())
    if result:
        return {"status": "DISTILLED", "portal": portal.lower(), "content_length": len(result)}
    return {"status": "FAILED", "portal": portal.lower(), "detail": "Distillation returned no output or no episodes exist."}



@app.get("/", response_class=HTMLResponse)
def index():
    html_file = config.static_dir / "dashboard.html"
    if html_file.exists():
        return HTMLResponse(
            html_file.read_text(encoding="utf-8"),
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        )
    return HTMLResponse("<h1>Autonomous Job Application Dashboard Loading...</h1>")


if __name__ == "__main__":
    import uvicorn
    print("\n" + "=" * 60)
    print("  Autonomous Job Application Command Center & MCP Server")
    print(f"  Dashboard: http://127.0.0.1:{config.server_port}")
    print(f"  MCP SSE:   http://127.0.0.1:{config.server_port}/sse")
    print("=" * 60 + "\n")
    uvicorn.run(app, host=config.server_host, port=config.server_port)

