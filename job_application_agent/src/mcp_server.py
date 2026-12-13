import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional

from mcp.server.fastmcp import FastMCP

from .config import config
from .file_store import LayeredFileStore
from .memory_manager import MemoryManager
from .supabase_db import SupabaseJobDatabase
from .task_queue import task_queue

logger = logging.getLogger(__name__)

BASE_DIR = config.base_dir
db = SupabaseJobDatabase()
file_store = LayeredFileStore()
memory_mgr = MemoryManager()

# Initialize FastMCP Server
mcp = FastMCP("job-application-system")


# --- MCP TOOLS ---

@mcp.tool(
    name="apply_to_job",
    description="Asynchronously enqueues an autonomous job application task into the queue. Accepts target URL, fine-tuned resume, job context, and engine selection."
)
def apply_to_job(
    url: str,
    mode: str = "test",
    resume_url: Optional[str] = None,
    job_description: Optional[str] = None,
    company_description: Optional[str] = None,
    profile_override: Optional[Dict[str, Any]] = None,
    engine: Optional[str] = None,
    priority: int = 0
) -> Dict[str, Any]:
    """
    Enqueues a job application task into the queue.
    - url: Target job application URL.
    - mode: 'test' (safely halts at final review page with screenshot) or 'real' (submits).
    - resume_url: Path or Cloudflare R2 URL to customized resume (from Agent 4 Resume Finetuner).
    - job_description: Contextual JRD from Agent 2 Job Analysis Agent.
    - company_description: Company intelligence from Agent 2.
    - profile_override: Candidate facts override dictionary.
    - engine: 'claude' or 'agy'.
    """
    profile_data = dict(profile_override or {})
    if job_description:
        profile_data["job_description"] = job_description
    if company_description:
        profile_data["company_description"] = company_description
    if engine:
        profile_data["engine"] = engine

    task_id = db.enqueue_to_queue(
        job_url=url,
        mode=mode,
        resume_url=resume_url or "",
        profile_override=profile_data if profile_data else None,
        priority=priority
    )
    # Also feed local in-memory worker queue for immediate background execution
    task_queue.enqueue(job_url=url, mode=mode, profile_override=profile_data, resume_url=resume_url)
    return {
        "task_id": task_id,
        "status": "QUEUED",
        "job_url": url,
        "mode": mode,
        "resume_url": resume_url,
        "engine": engine or config.default_engine,
        "priority": priority,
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


@mcp.tool(
    name="get_queue_status",
    description="Fetches real-time metrics of the Supabase task queue (QUEUED, CLAIMED, COMPLETED, FAILED counts)."
)
def get_queue_status() -> Dict[str, Any]:
    return db.get_queue_metrics()


@mcp.tool(
    name="draft_narrative_response",
    description="Generates tailored, high-impact, STAR-formatted narrative answers for subjective application questions (e.g. 'tell about project', 'why leave/join', 'challenging technical problem'). Uses deep candidate project dossier."
)
def draft_narrative_response(
    question: str,
    company: str = "",
    role: str = "",
    max_words: Optional[int] = None
) -> Dict[str, Any]:
    from .narrative_copilot import generate_narrative_answer
    answer = generate_narrative_answer(
        question=question,
        company=company,
        role=role,
        max_words=max_words
    )
    return {
        "question": question,
        "company": company,
        "role": role,
        "answer": answer,
        "word_count": len(answer.split())
    }


@mcp.tool(
    name="answer_application_question",
    description="Answers subjective job application questions (e.g. why join, challenges, projects) using ground truth candidate dossier or external QA agent."
)
def answer_application_question(
    question: str,
    company: str = "",
    role: str = "",
    max_words: Optional[int] = None
) -> Dict[str, Any]:
    from .narrative_copilot import generate_narrative_answer
    answer = generate_narrative_answer(
        question=question,
        company=company,
        role=role,
        max_words=max_words
    )
    return {
        "question": question,
        "company": company,
        "role": role,
        "answer": answer,
        "word_count": len(answer.split())
    }


# --- MCP RESOURCES ---

@mcp.resource("queue://status", mime_type="application/json")
def resource_queue_status() -> str:
    """Returns current Supabase task queue metrics."""
    return json.dumps(db.get_queue_metrics(), indent=2)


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
    html_path = config.static_dir / "dashboard.html"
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
