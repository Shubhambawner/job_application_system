"""
Jobs Dashboard FastAPI Server.
Exposes REST APIs and serves the consolidated central command dashboard.
"""

import logging
from pathlib import Path
from typing import Optional, List
from fastapi import FastAPI, Query, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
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


@app.get("/api/jobs/{job_id}")
async def get_job_detail(job_id: str):
    job = service.get_job_by_id(job_id)
    if not job:
        return {"error": "Job not found"}
    return job


@app.post("/api/jobs/{job_id}/enrich")
async def enrich_job(job_id: str):
    """Enriches a specific job posting on-demand with full JD and company contacts."""
    try:
        from job_search_system.linkedin_source import LinkedInJobSource
        from job_search_system.repository import JobRepository

        repo = JobRepository()
        source = LinkedInJobSource()

        source_job_id = job_id
        if "-" in job_id and len(job_id) > 20:
            if repo.supabase:
                res = repo.supabase.table("job_postings").select("source_job_id").eq("id", job_id).limit(1).execute()
                if res.data:
                    source_job_id = res.data[0].get("source_job_id")

        detail = await source.enrich_job_detail(source_job_id)
        if detail and detail.jrd_text:
            repo.save_job_detail(detail)
            return {
                "status": "success",
                "job_id": source_job_id,
                "jrd_length": len(detail.jrd_text),
                "company": detail.company.name,
                "title": detail.title,
                "contacts_count": len(detail.contacts)
            }
        return {"status": "error", "message": "Failed to extract job description from page"}
    except Exception as e:
        logger.error("Error enriching job %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


@app.post("/api/jobs/enrich-batch")
async def trigger_batch_enrich(background_tasks: BackgroundTasks, limit: int = 10):
    """Triggers background enrichment pass for up to `limit` un-enriched jobs."""
    async def _run_batch():
        try:
            from job_search_system.linkedin_source import LinkedInJobSource
            from job_search_system.repository import JobRepository
            import asyncio

            repo = JobRepository()
            source = LinkedInJobSource()
            if repo.supabase:
                res = repo.supabase.table("job_postings").select("source_job_id").is_("jrd_text", "null").limit(limit).execute()
                target = res.data or []
            else:
                target = []
            for j in target:
                jid = j.get("source_job_id")
                try:
                    d = await source.enrich_job_detail(jid)
                    if d and d.jrd_text:
                        repo.save_job_detail(d)
                except Exception as ex:
                    logger.warning("Batch enrich error for %s: %s", jid, ex)
                await asyncio.sleep(2.5)
        except Exception as e:
            logger.error("Background batch enrich error: %s", e)

    import asyncio
    asyncio.create_task(_run_batch())
    return {"status": "started", "message": f"Background batch enrichment triggered for up to {limit} jobs."}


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


@app.get("/api/cold-mailer/templates")
async def get_cold_mail_templates():
    return service.get_cold_mail_templates()


@app.get("/api/cold-mailer/templates/{template_id}")
async def get_cold_mail_template(template_id: str):
    template = service.get_cold_mail_template(template_id)
    if not template:
        return {"error": "Template not found"}
    return template


class ColdMailTemplatePayload(BaseModel):
    name: Optional[str] = None
    keywords: Optional[List[str]] = None
    subject: Optional[str] = None
    body_html: Optional[str] = None
    is_active: Optional[bool] = None


@app.put("/api/cold-mailer/templates/{template_id}")
async def update_cold_mail_template(template_id: str, payload: ColdMailTemplatePayload):
    fields = {k: v for k, v in payload.model_dump().items() if v is not None}
    return service.update_cold_mail_template(template_id, fields)


@app.get("/api/mode")
async def get_mode():
    return {"mode": get_global_system_mode()}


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
