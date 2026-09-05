import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional

from mcp.server.fastmcp import FastMCP

from .db import JobDatabase
from .file_store import LayeredFileStore
from .memory_manager import MemoryManager
from .task_queue import task_queue

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
db = JobDatabase()
file_store = LayeredFileStore()
memory_mgr = MemoryManager()

# Initialize FastMCP Server
mcp = FastMCP("job-application-system")


# --- MCP TOOLS ---

@mcp.tool(
    name="apply_to_job",
    description="Asynchronously enqueues an autonomous job application task. Returns task_id immediately without blocking."
)
def apply_to_job(
    url: str,
    mode: str = "test",
    profile_override: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Enqueues a job application task. Mode can be 'test' (stops at review) or 'real' (submits)."""
    task_id = task_queue.enqueue(job_url=url, mode=mode, profile_override=profile_override)
    return {
        "task_id": task_id,
        "status": "QUEUED",
        "job_url": url,
        "mode": mode,
        "message": f"Job application queued. Poll get_task_status('{task_id}') or read resource tasks://{task_id}."
    }


@mcp.tool(
    name="get_task_status",
    description="Fetches the current status, full execution details, and layered artifacts for a specific task ID."
)
def get_task_status(task_id: str) -> Dict[str, Any]:
    task = db.get_task_detail(task_id)
    if not task:
        return {"error": f"Task '{task_id}' not found."}
    
    # Enrich with active status if currently in progress
    active = task_queue.get_active_task()
    if active and active.get("task_id") == task_id:
        task["active_running"] = True
    return task


@mcp.tool(
    name="list_tasks",
    description="Returns a paginated list of partial-detail task records with aggregate metrics."
)
def list_tasks(
    page: int = 1,
    page_size: int = 10,
    status: Optional[str] = None
) -> Dict[str, Any]:
    rows, total = db.get_tasks_paginated(page=page, page_size=page_size, status=status)
    stats = db.get_aggregate_stats()
    total_pages = max(1, (total + page_size - 1) // page_size)
    active = task_queue.get_active_task()
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
        "tasks": rows,
        "stats": stats,
        "active_task": active
    }


@mcp.tool(
    name="get_portal_memory",
    description="Reads the open-text permanent memory playbook for a specific portal family (e.g. ashby, workday, greenhouse)."
)
def get_portal_memory(portal: str) -> Dict[str, Any]:
    playbook = memory_mgr.get_playbook(portal)
    return {"portal": portal, "content": playbook}


# --- MCP RESOURCES ---

@mcp.resource("tasks://list", mime_type="application/json")
def resource_tasks_list() -> str:
    """Returns a list of the 20 most recent tasks in JSON format."""
    rows, total = db.get_tasks_paginated(page=1, page_size=20)
    stats = db.get_aggregate_stats()
    return json.dumps({
        "tasks": rows,
        "total": total,
        "stats": stats
    }, indent=2)


@mcp.resource("tasks://{task_id}", mime_type="application/json")
def resource_task_detail(task_id: str) -> str:
    """Returns the full details and layered artifacts of a specific task."""
    task = db.get_task_detail(task_id)
    if not task:
        return json.dumps({"error": "Not found"})
    return json.dumps(task, indent=2)


@mcp.resource("dashboard://ui", mime_type="text/html")
def resource_dashboard_ui() -> str:
    """Returns the Dashboard web UI HTML."""
    html_path = BASE_DIR / "static" / "dashboard.html"
    if html_path.exists():
        return html_path.read_text(encoding="utf-8")
    return "<html><body><h1>Job Application Dashboard</h1></body></html>"


@mcp.resource("memory://portals/{portal}", mime_type="text/markdown")
def resource_portal_memory(portal: str) -> str:
    """Returns the permanent memory playbook markdown for a portal family."""
    return memory_mgr.get_playbook(portal)


if __name__ == "__main__":
    import sys
    # Runs standard MCP server over stdio
    mcp.run(transport="stdio")
