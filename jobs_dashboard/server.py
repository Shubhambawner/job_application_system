"""
Jobs Dashboard FastAPI Server.
Exposes REST APIs and serves the consolidated central command dashboard.
"""

import logging
from pathlib import Path
from typing import Optional, List
from fastapi import FastAPI, Query, BackgroundTasks, HTTPException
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


@app.get("/api/jobs/{job_id}/stage-telemetry")
async def get_job_stage_telemetry(job_id: str):
    telemetry = service.get_job_stage_telemetry(job_id)
    if not telemetry:
        return {"error": "Job not found"}
    return telemetry


@app.get("/api/jobs/{job_id}/raw-db")
async def get_job_raw_db(job_id: str):
    """Returns raw, untouched Supabase table records and Redis queue metrics for the job."""
    data = service.get_job_raw_db(job_id)
    if not data:
        return {"error": "Job not found"}
    return data


@app.post("/api/jobs/{job_id}/fetch-detail")
@app.post("/api/jobs/{job_id}/enrich")  # Backward compatibility alias
async def fetch_job_detail(job_id: str):
    """Fetches and scrapes full JD and posted recruiters from LinkedIn for a specific job."""
    from job_search_system.linkedin_source import LinkedInJobSource, ScrapeDetailError
    from job_search_system.repository import JobRepository
    from job_application_agent.launch_browser import is_port_open, launch_browser
    import asyncio

    repo = JobRepository()
    source = LinkedInJobSource()

    if not is_port_open(source.cdp_port):
        logger.info("Search CDP port %d not open; auto-launching before scrape...", source.cdp_port)
        launch_browser(role="search", port=source.cdp_port)
        for _ in range(25):
            if is_port_open(source.cdp_port):
                break
            await asyncio.sleep(0.4)

    source_job_id = job_id
    try:
        if "-" in job_id and len(job_id) > 20:
            if repo.supabase:
                res = repo.supabase.table("job_postings").select("source_job_id").eq("id", job_id).limit(1).execute()
                if res.data:
                    source_job_id = res.data[0].get("source_job_id")

        detail = await source.scrape_job_detail(source_job_id)
        repo.save_job_detail(detail)
        return {
            "status": "success",
            "job_id": source_job_id,
            "jrd_length": len(detail.jrd_text),
            "company": detail.company.name,
            "title": detail.title,
            "contacts_count": len(detail.contacts)
        }
    except ScrapeDetailError as e:
        logger.error("Scrape failed for job %s [%s]: %s", source_job_id, e.reason, e.message)
        repo.mark_scrape_error(source.source_name, source_job_id, f"[{e.reason}] {e.message}")
        return {
            "status": "error",
            "reason": e.reason,
            "message": e.message,
            "page_url": e.page_url,
            "page_title": e.page_title
        }
    except Exception as e:
        logger.error("Error scraping job detail %s: %s", source_job_id, e)
        repo.mark_scrape_error(source.source_name, source_job_id, str(e))
        return {"status": "error", "reason": "unexpected_error", "message": str(e)}


@app.post("/api/jobs/scrape-batch")
@app.post("/api/jobs/enrich-batch")  # Backward compatibility alias
async def trigger_batch_scrape(background_tasks: BackgroundTasks, limit: int = 10):
    """Triggers background scraping pass to fetch JDs for up to `limit` jobs without full text."""
    async def _run_batch():
        try:
            from job_search_system.linkedin_source import LinkedInJobSource, ScrapeDetailError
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
                    d = await source.scrape_job_detail(jid)
                    repo.save_job_detail(d)
                except ScrapeDetailError as e:
                    logger.warning("Batch scrape error for %s [%s]: %s", jid, e.reason, e.message)
                    repo.mark_scrape_error(source.source_name, jid, f"[{e.reason}] {e.message}")
                except Exception as ex:
                    logger.warning("Batch scrape error for %s: %s", jid, ex)
                    repo.mark_scrape_error(source.source_name, jid, str(ex))
                await asyncio.sleep(2.5)
        except Exception as e:
            logger.error("Background batch scrape error: %s", e)

    import asyncio
    asyncio.create_task(_run_batch())
    return {"status": "started", "message": f"Background batch JD fetch triggered for up to {limit} jobs."}


@app.post("/api/jobs/{job_id}/enrich-recruiters")
async def enrich_job_recruiters(job_id: str):
    """Performs real enrichment: scouts recruiter contacts and discovers verified corporate emails."""
    try:
        import asyncio
        from job_enrichment_system.service import JobEnrichmentService
        from job_application_agent.launch_browser import is_port_open, launch_browser

        from job_enrichment_system.config import config as enrich_config
        scout_port = getattr(enrich_config, "scout_cdp_port", 9224)
        if not is_port_open(scout_port):
            logger.info("Scout CDP port %d not open; auto-launching before enrichment...", scout_port)
            launch_browser(role="scout", port=scout_port)
            for _ in range(25):
                if is_port_open(scout_port):
                    break
                await asyncio.sleep(0.4)

        enricher = JobEnrichmentService()
        # enrich_job() persists its own success/error state directly to
        # job_postings.metadata.enrichment -- no separate logging needed here.
        result = await asyncio.to_thread(enricher.enrich_job, job_id)
        return result
    except Exception as e:
        logger.error("Error running recruiter enrichment on %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


@app.get("/api/redis/queue-stats")
async def get_redis_queue_stats():
    """Returns live Upstash Redis Stream & DLQ metrics and consumer group pending counts."""
    try:
        from shared.redis_event_bus import event_bus
        return event_bus.get_queue_stats()
    except Exception as e:
        logger.error("Error fetching Redis queue stats: %s", e)
        return {"healthy": False, "stream_length": 0, "dlq_length": 0, "groups": [], "error": str(e)}


@app.post("/api/redis/reconcile")
async def trigger_redis_reconcile():
    """Runs pipeline reconciliation pass to seed interrupted/unprocessed jobs into Redis Stream."""
    try:
        from shared.event_orchestrator import EventOrchestrator
        orchestrator = EventOrchestrator()
        stats = orchestrator.reconcile_pending_pipeline()
        return {"status": "success", "reconciled": stats}
    except Exception as e:
        logger.error("Error reconciling Redis pipeline: %s", e)
        return {"status": "error", "message": str(e)}


def _record_filter_error(sb, job_posting_id: Optional[str], message: str) -> None:
    """
    Records a failed filter attempt directly on job_postings.metadata.filter_error,
    mirroring how job_enrichment_system already persists its own error state
    (job_postings.metadata.enrichment) -- so filter failures stay visible
    without needing a separate table.
    """
    if not sb or not job_posting_id:
        return
    try:
        from datetime import datetime, timezone
        res = sb.table("job_postings").select("metadata").eq("id", job_posting_id).limit(1).execute()
        meta = (res.data[0].get("metadata") if res.data else None) or {}
        meta["filter_error"] = {"message": message[:2000], "timestamp": datetime.now(timezone.utc).isoformat()}
        sb.table("job_postings").update({"metadata": meta}).eq("id", job_posting_id).execute()
    except Exception as e:
        logger.warning("Failed to record filter error for job %s: %s", job_posting_id, e)


@app.post("/api/jobs/{job_id}/filter")
async def filter_job_endpoint(job_id: str):
    """Triggers AI evaluation for a single job posting."""
    actual_id = None
    sb = None
    try:
        from job_filter_agent.service import JobFilterService
        from shared.supabase_client import SupabaseManager

        sb = SupabaseManager().get_client()
        query = sb.table("job_postings").select("*, companies(*)").limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()

        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found in database."}

        j = res.data[0]
        actual_id = j.get("id")
        jrd = j.get("jrd_text") or ""
        if len(jrd.strip()) < 50:
            _record_filter_error(sb, actual_id, "Job description is missing")
            return {"status": "error", "message": "Job description is missing. Please fetch/scrape JD first."}

        comp_name = (
            j.get("companies", {}).get("name")
            if isinstance(j.get("companies"), dict)
            else j.get("company_name", "")
        )
        job_dict = {
            "source": j.get("source", "linkedin"),
            "source_job_id": j.get("source_job_id") or str(actual_id),
            "title": j.get("title", ""),
            "company_name": comp_name,
            "jrd_text": jrd,
            "apply_url": j.get("apply_url"),
            "metadata": j.get("metadata") or {}
        }

        filter_service = JobFilterService()
        decision = filter_service.filter_and_record_job(actual_id, job_dict)
        # filter_and_record_job() already persists decision/reason/tier/yoe
        # directly onto job_postings -- no separate logging needed on success.
        return {
            "status": "success",
            "job_id": actual_id,
            "decision": decision.decision,
            "reason": decision.reason,
            "company_tier": decision.company_tier,
            "extracted_yoe": decision.extracted_yoe
        }
    except Exception as e:
        logger.error("Error filtering job %s: %s", job_id, e)
        _record_filter_error(sb, actual_id, str(e))
        return {"status": "error", "message": str(e)}


@app.post("/api/jobs/{job_id}/tailor-resume")
async def tailor_resume_endpoint(job_id: str, bypass_filter: bool = Query(False), subtype: Optional[str] = Query(None)):
    """Triggers specialized ATS resume tailoring for a job. Supports bypass_filter=True and subtype override."""
    try:
        from job_resume_tailor_agent.service import ResumeTailorService
        from shared.supabase_client import SupabaseManager

        sb = SupabaseManager().get_client()
        query = sb.table("job_postings").select("id, decision, jrd_text").limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()

        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found."}

        j = res.data[0]
        actual_id = j.get("id")
        if j.get("decision") != "YES" and not bypass_filter:
            return {"status": "error", "message": f"Job is not approved (decision: {j.get('decision')}). Set bypass_filter=true to tailor anyway."}

        resume_service = ResumeTailorService()
        result = resume_service.tailor_for_job(actual_id, forced_subtype=subtype)
        return result
    except Exception as e:
        logger.error("Error tailoring resume for %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


@app.post("/api/jobs/{job_id}/draft-cold-mail")
async def draft_cold_mail_endpoint(job_id: str, bypass_filter: bool = Query(False)):
    """Generates personalized Gmail outreach draft. Supports bypass_filter=True."""
    try:
        from job_cold_mailer_agent.service import ColdMailerService
        from shared.supabase_client import SupabaseManager

        sb = SupabaseManager().get_client()
        query = sb.table("job_postings").select("id, decision").limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()

        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found."}

        j = res.data[0]
        actual_id = j.get("id")
        if j.get("decision") != "YES" and not bypass_filter:
            return {"status": "error", "message": f"Job is not approved (decision: {j.get('decision')}). Set bypass_filter=true to draft anyway."}

        cold_mailer = ColdMailerService()
        result = cold_mailer.draft_for_job(actual_id)
        return result
    except Exception as e:
        logger.error("Error drafting cold email for %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


APPLICATION_TERMINAL_STATUSES = ["SUBMITTED", "READY_FOR_REVIEW", "COMPLETED"]


@app.post("/api/jobs/{job_id}/enqueue-application")
async def enqueue_application_endpoint(job_id: str, force: bool = Query(False), bypass_filter: bool = Query(False)):
    """Enqueues job into task_queue for CDP browser worker execution. Supports force=True and bypass_filter=True."""
    try:
        from shared.queue_manager import ResilientQueueManager
        from shared.supabase_client import SupabaseManager
        from shared.application_skip_rules import evaluate_skip

        sb = SupabaseManager().get_client()
        query = sb.table("job_postings").select("id, decision, apply_url, apply_type, companies(name)").limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()

        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found."}

        j = res.data[0]
        actual_id = j.get("id")
        apply_url = j.get("apply_url")
        if not apply_url:
            return {"status": "error", "message": "Job does not have an apply_url."}

        if j.get("decision") != "YES" and not bypass_filter and not force:
            return {"status": "error", "message": f"Job is not approved (decision: {j.get('decision')}). Application requires Filter YES or force/bypass_filter=True."}

        # --- Deterministic Skip Rules (Easy Apply + Company block-list) ---
        apply_type = j.get("apply_type", "")
        company_name = (j.get("companies") or {}).get("name", "") if isinstance(j.get("companies"), dict) else ""
        should_skip, skip_reason = evaluate_skip(apply_url, apply_type, company_name)
        if should_skip:
            # Record as a FAILED task so the right panel shows it and allows re-triggering
            try:
                from shared.queue_manager import ResilientQueueManager as QM
                from datetime import datetime, timezone
                task_id = f"skip_{actual_id[:8]}_{int(datetime.now(timezone.utc).timestamp())}"
                sb.table("tasks").insert({
                    "id": task_id,
                    "job_url": apply_url,
                    "job_posting_id": actual_id,
                    "status": "FAILED",
                    "mode": "skip",
                    "summary": skip_reason,
                    "error_message": skip_reason,
                    "portal_family": "skipped",
                }).execute()
            except Exception as _skip_rec_err:
                logger.warning("Could not record skip task for %s: %s", job_id, _skip_rec_err)
            return {"status": "skipped", "reason": skip_reason, "job_id": actual_id}

        # Terminal Rule: a job already SUBMITTED/READY_FOR_REVIEW/COMPLETED must
        # never be re-enqueued, even with force=True -- force only bypasses the
        # "already actively running" guard below, not a genuine prior success.
        submitted_task = (
            sb.table("tasks")
            .select("id, status")
            .eq("job_url", apply_url)
            .in_("status", APPLICATION_TERMINAL_STATUSES)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        if submitted_task.data and len(submitted_task.data) > 0:
            prior = submitted_task.data[0]
            return {
                "status": "blocked",
                "message": f"Application already {prior.get('status')} (task {prior.get('id')}). Re-application is not allowed once submitted.",
                "task_id": prior.get("id")
            }

        # Find linked tailored resume if available
        resume_url = None
        try:
            r_res = sb.table("tailored_resumes").select("pdf_url, google_docs_url, resume_drive_url").eq("job_posting_id", actual_id).order("created_at", desc=True).limit(1).execute()
            if r_res.data:
                resume_url = r_res.data[0].get("pdf_url") or r_res.data[0].get("google_docs_url")
        except Exception:
            pass

        # Strict Retry Rule: If already QUEUED or PROCESSING, block retry until error state occurs
        existing_queue = (
            sb.table("task_queue")
            .select("id, task_id, status")
            .eq("job_url", apply_url)
            .in_("status", ["QUEUED", "PROCESSING"])
            .limit(1)
            .execute()
        )
        if existing_queue.data and len(existing_queue.data) > 0 and not force:
            active_item = existing_queue.data[0]
            return {
                "status": "blocked",
                "message": f"Task {active_item.get('task_id')} is already active in '{active_item.get('status')}'. Retry is only eligible when errored out.",
                "task_id": active_item.get("task_id")
            }

        queue_mgr = ResilientQueueManager()
        task = queue_mgr.enqueue_application_task(
            job_url=apply_url,
            resume_url=resume_url,
            job_posting_id=actual_id,
            priority=1,
            force=force
        )
        return {"status": "success", "task_id": task.get("task_id"), "job_url": apply_url, "forced": force}
    except Exception as e:
        logger.error("Error enqueuing application for %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


@app.post("/api/jobs/{job_id}/pause")
async def pause_job_endpoint(job_id: str):
    """Manually pauses a job. Currently executing node finishes, but downstream nodes will not pick it up."""
    try:
        from shared.supabase_client import SupabaseManager
        sb = SupabaseManager().get_client()
        query = sb.table("job_postings").select("id, title, status").limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()
        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found."}
        actual_id = res.data[0]["id"]
        sb.table("job_postings").update({"status": "PAUSED"}).eq("id", actual_id).execute()
        logger.info("Job %s marked as PAUSED", actual_id)
        return {"status": "success", "job_id": actual_id, "pipeline_status": "PAUSED"}
    except Exception as e:
        logger.error("Error pausing job %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


@app.post("/api/jobs/{job_id}/resume")
async def resume_job_endpoint(job_id: str, background_tasks: BackgroundTasks):
    """Resumes a paused or errored job, setting status to PROCESSING and triggering the next eligible node."""
    try:
        from shared.supabase_client import SupabaseManager
        sb = SupabaseManager().get_client()
        query = sb.table("job_postings").select("id, title, status").limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()
        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found."}
        actual_id = res.data[0]["id"]
        sb.table("job_postings").update({"status": "PROCESSING"}).eq("id", actual_id).execute()
        logger.info("Job %s marked as PROCESSING (Resumed)", actual_id)

        # Trigger cascade in background to process from next eligible node
        background_tasks.add_task(run_job_cascade, actual_id)
        return {"status": "success", "job_id": actual_id, "pipeline_status": "PROCESSING"}
    except Exception as e:
        logger.error("Error resuming job %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


@app.post("/api/jobs/pause-all")
async def pause_all_jobs_endpoint():
    """Pauses all jobs in the database."""
    try:
        from shared.supabase_client import SupabaseManager
        sb = SupabaseManager().get_client()
        sb.table("job_postings").update({"status": "PAUSED"}).neq("status", "COMPLETE").execute()
        logger.info("All non-complete jobs marked as PAUSED")
        return {"status": "success", "message": "All non-complete jobs marked as PAUSED"}
    except Exception as e:
        logger.error("Error pausing all jobs: %s", e)
        return {"status": "error", "message": str(e)}


@app.post("/api/jobs/resume-all")
async def resume_all_jobs_endpoint(background_tasks: BackgroundTasks):
    """Resumes all paused jobs, setting them to PROCESSING."""
    try:
        from shared.supabase_client import SupabaseManager
        sb = SupabaseManager().get_client()
        res = sb.table("job_postings").select("id").eq("status", "PAUSED").execute()
        paused_jobs = res.data or []
        for p in paused_jobs:
            pid = p["id"]
            sb.table("job_postings").update({"status": "PROCESSING"}).eq("id", pid).execute()
            background_tasks.add_task(run_job_cascade, pid)
        logger.info("Resumed %d paused jobs", len(paused_jobs))
        return {"status": "success", "resumed_count": len(paused_jobs)}
    except Exception as e:
        logger.error("Error resuming all jobs: %s", e)
        return {"status": "error", "message": str(e)}


@app.post("/api/jobs/{job_id}/run-cascade")
async def run_job_cascade(job_id: str):
    """Runs all remaining eligible stages sequentially for a single job with pause and error gating."""
    try:
        from shared.supabase_client import SupabaseManager
        sb = SupabaseManager().get_client()

        query = sb.table("job_postings").select("*, companies(*)").limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()

        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found."}

        j = res.data[0]
        actual_id = j.get("id")
        
        # Check initial gating: if PAUSED or ERRORED, halt
        initial_status = (j.get("status") or "").upper()
        if initial_status in ["PAUSED", "ERRORED", "COMPLETE"]:
            logger.info("[CASCADE] Job %s is %s; will not execute cascade.", actual_id, initial_status)
            return {"status": "halted", "pipeline_status": initial_status, "message": f"Job is currently {initial_status}"}

        # Set status to PROCESSING
        sb.table("job_postings").update({"status": "PROCESSING"}).eq("id", actual_id).execute()

        def _is_paused():
            chk = sb.table("job_postings").select("status").eq("id", actual_id).limit(1).execute()
            return chk.data and chk.data[0].get("status") == "PAUSED"

        steps_executed = {}

        # Stage 1: Scrape if missing
        if _is_paused():
            return {"status": "paused", "message": "Cascade halted: Job paused"}

        jrd = j.get("jrd_text") or ""
        if len(jrd.strip()) < 50:
            logger.info("[CASCADE] Job %s needs JD scrape...", actual_id)
            from job_search_system.linkedin_source import LinkedInJobSource, ScrapeDetailError
            from job_search_system.repository import JobRepository
            source = LinkedInJobSource()
            repo = JobRepository()
            try:
                detail = await source.scrape_job_detail(j.get("source_job_id") or actual_id)
                repo.save_job_detail(detail)
                jrd = detail.jrd_text
                steps_executed["scrape"] = {"status": "success", "word_count": len(jrd.split())}
            except ScrapeDetailError as e:
                steps_executed["scrape"] = {"status": "error", "reason": e.reason, "message": e.message}
                sb.table("job_postings").update({"status": "ERRORED"}).eq("id", actual_id).execute()
                return {"status": "stopped", "reason": e.reason, "message": e.message, "steps": steps_executed}
        else:
            steps_executed["scrape"] = {"status": "skipped", "message": "Already scraped"}

        # Stage 2: Filter if not evaluated
        if _is_paused():
            return {"status": "paused", "message": "Cascade halted: Job paused"}

        dec = j.get("decision")
        if not dec:
            logger.info("[CASCADE] Job %s evaluating filter...", actual_id)
            from job_filter_agent.service import JobFilterService
            comp_name = j.get("companies", {}).get("name") if isinstance(j.get("companies"), dict) else j.get("company_name", "")
            job_dict = {
                "source": j.get("source", "linkedin"),
                "source_job_id": j.get("source_job_id") or str(actual_id),
                "title": j.get("title", ""),
                "company_name": comp_name,
                "jrd_text": jrd,
                "apply_url": j.get("apply_url"),
                "metadata": j.get("metadata") or {}
            }
            filter_res = JobFilterService().filter_and_record_job(actual_id, job_dict)
            dec = filter_res.decision
            steps_executed["filter"] = {"status": "success", "decision": dec, "reason": filter_res.reason, "tier": filter_res.company_tier}
        else:
            steps_executed["filter"] = {"status": "skipped", "decision": dec}

        if dec == "NO":
            sb.table("job_postings").update({"status": "COMPLETE"}).eq("id", actual_id).execute()
            return {"status": "completed", "pipeline_status": "COMPLETE", "reason": "Filtered as NO (rejected)", "steps": steps_executed}

        # Stage 3: Enrichment
        if _is_paused():
            return {"status": "paused", "message": "Cascade halted: Job paused"}

        enrich_meta = (j.get("metadata") or {}).get("enrichment") or {}
        if not j.get("is_enriched") and enrich_meta.get("status") not in ["DONE", "NOT_EXPOSED"]:
            logger.info("[CASCADE] Job %s scouting recruiters & emails...", actual_id)
            from job_enrichment_system.service import JobEnrichmentService
            enr_res = JobEnrichmentService().enrich_job(actual_id)
            steps_executed["enrichment"] = enr_res
        else:
            steps_executed["enrichment"] = {"status": "skipped", "message": "Already enriched or not exposed"}

        # Stage 4: Resume Tailoring
        if _is_paused():
            return {"status": "paused", "message": "Cascade halted: Job paused"}

        if not j.get("resume_tailored"):
            logger.info("[CASCADE] Job %s tailoring resume...", actual_id)
            from job_resume_tailor_agent.service import ResumeTailorService
            tailor_res = ResumeTailorService().tailor_for_job(actual_id)
            steps_executed["resume"] = tailor_res
        else:
            steps_executed["resume"] = {"status": "skipped", "message": "Already tailored"}

        # Stage 5: Cold Outreach Draft
        if _is_paused():
            return {"status": "paused", "message": "Cascade halted: Job paused"}

        if not j.get("cold_mail_drafted"):
            logger.info("[CASCADE] Job %s attempting cold email draft...", actual_id)
            from job_cold_mailer_agent.service import ColdMailerService
            draft_res = ColdMailerService().draft_for_job(actual_id)
            steps_executed["cold_mail"] = draft_res
        else:
            steps_executed["cold_mail"] = {"status": "skipped", "message": "Already drafted"}

        # Stage 6: Application Enqueue
        if _is_paused():
            return {"status": "paused", "message": "Cascade halted: Job paused"}

        apply_url = j.get("apply_url")
        if apply_url:
            from shared.queue_manager import ResilientQueueManager
            # Find tailored resume if any
            r_res = sb.table("tailored_resumes").select("pdf_url, google_docs_url").eq("job_posting_id", actual_id).order("created_at", desc=True).limit(1).execute()
            r_url = r_res.data[0].get("pdf_url") if r_res.data else None
            q_res = ResilientQueueManager().enqueue_application_task(job_url=apply_url, resume_url=r_url, job_posting_id=actual_id, priority=1)
            steps_executed["application"] = {"status": "enqueued", "task_id": q_res.get("task_id")}

        # Check if terminal state reached
        sb.table("job_postings").update({"status": "COMPLETE"}).eq("id", actual_id).execute()
        return {"status": "completed", "pipeline_status": "COMPLETE", "job_id": actual_id, "steps": steps_executed}
    except Exception as e:
        logger.error("Error in cascade for %s: %s", job_id, e)
        try:
            sb.table("job_postings").update({"status": "ERRORED"}).eq("id", actual_id).execute()
        except Exception:
            pass
        return {"status": "error", "pipeline_status": "ERRORED", "message": str(e)}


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


# ── Page routes for sub-pages ──────────────────────────────────────────────

@app.get("/templates", response_class=HTMLResponse)
async def serve_templates_page():
    f = static_dir / "templates.html"
    return HTMLResponse(content=f.read_text(encoding="utf-8"))

@app.get("/profile", response_class=HTMLResponse)
async def serve_profile_page():
    f = static_dir / "profile.html"
    return HTMLResponse(content=f.read_text(encoding="utf-8"))


# ── Candidate Profile API ──────────────────────────────────────────────────

@app.get("/api/profile")
async def get_candidate_profile():
    """Returns the full candidate profile as {entries: [{label, value, description}]}."""
    try:
        import sys
        _root = Path(__file__).resolve().parent.parent
        if str(_root) not in sys.path:
            sys.path.insert(0, str(_root))
        from job_application_agent.src.profile_loader import get_raw_profile_json
        return get_raw_profile_json()
    except Exception as e:
        logger.error("Profile read error: %s", e)
        return {"entries": [], "error": str(e)}


class ProfileEntry(BaseModel):
    label: str
    value: str
    description: Optional[str] = ""

class ProfilePayload(BaseModel):
    entries: List[ProfileEntry]

@app.put("/api/profile")
async def save_candidate_profile(payload: ProfilePayload):
    """Saves the full candidate profile entries list to Supabase."""
    try:
        import sys
        _root = Path(__file__).resolve().parent.parent
        if str(_root) not in sys.path:
            sys.path.insert(0, str(_root))
        from job_application_agent.src.profile_loader import save_candidate_profile as _save
        entries = [e.model_dump() for e in payload.entries]
        count = _save(entries)
        return {"status": "success", "saved": count}
    except Exception as e:
        logger.error("Profile save error: %s", e)
        return {"status": "error", "message": str(e)}


# ── Blocked Companies & Application Skip-List APIs ──────────────────────────

@app.get("/api/skip-rules")
async def get_skip_rules():
    """Returns the current deterministic skip-list (companies + patterns)."""
    try:
        from shared.blocked_companies import get_blocked_companies_config
        from shared.application_skip_rules import EASY_APPLY_URL_PATTERNS
        cfg = get_blocked_companies_config()
        return {
            "skip_companies": cfg.get("skip_companies", []),
            "current_employers": cfg.get("current_employers", []),
            "blacklisted_companies": cfg.get("blacklisted_companies", []),
            "easy_apply_patterns": EASY_APPLY_URL_PATTERNS
        }
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/blocked-companies")
async def get_blocked_companies_endpoint():
    """Returns the unified blocked companies configuration (current employers, blacklist, manual apply)."""
    try:
        from shared.blocked_companies import get_blocked_companies_config
        cfg = get_blocked_companies_config()
        # Provide both singular and plural for frontend & API compatibility
        cfg["current_employer"] = cfg.get("current_employers", [])
        return cfg
    except Exception as e:
        logger.error("Error reading blocked companies config: %s", e)
        return {"error": str(e)}


class BlockedCompaniesPayload(BaseModel):
    current_employers: Optional[List[str]] = None
    current_employer: Optional[List[str]] = None
    blacklisted_companies: Optional[List[str]] = None
    skip_companies: Optional[List[str]] = None


@app.post("/api/blocked-companies")
async def save_blocked_companies_endpoint(payload: BlockedCompaniesPayload):
    """Updates the unified blocked companies configuration in Supabase and memory."""
    try:
        from shared.blocked_companies import save_blocked_companies_config, get_blocked_companies_config
        employers = payload.current_employers if payload.current_employers is not None else payload.current_employer
        saved = save_blocked_companies_config(
            current_employers=employers,
            blacklisted_companies=payload.blacklisted_companies,
            skip_companies=payload.skip_companies
        )
        cfg = get_blocked_companies_config()
        cfg["current_employer"] = cfg.get("current_employers", [])
        return {"status": "success", "db_persisted": saved, "config": cfg}
    except Exception as e:
        logger.error("Error saving blocked companies config: %s", e)
        return {"status": "error", "message": str(e)}


# ── Middle-Stage Manual Enqueue & Ingestion APIs ────────────────────────────

class ManualJobPayload(BaseModel):
    title: str
    company_name: Optional[str] = None
    company: Optional[str] = None
    apply_url: Optional[str] = None
    location: Optional[str] = "Remote"
    jrd_text: Optional[str] = None
    employment_type: Optional[str] = "Full-time"
    target_stage: Optional[str] = "ingest"  # "ingest", "filter", "enrichment", "resume", "cold_mail", "application", "cascade"
    resume_url: Optional[str] = None
    force: Optional[bool] = False


@app.post("/api/jobs/manual-create")
async def manual_create_job(payload: ManualJobPayload, background_tasks: BackgroundTasks):
    """
    Manually creates a job posting from any source (URL, pasted JD) and enqueues to any target stage.
    """
    import time
    from datetime import datetime, timezone
    try:
        from shared.supabase_client import SupabaseManager
        from shared.blocked_companies import evaluate_company_policy

        comp_name = (payload.company_name or payload.company or "").strip()
        # Guard: check blocked companies policy
        is_blocked, cat, reason = evaluate_company_policy(comp_name)
        if is_blocked and cat in ("CURRENT_EMPLOYER", "BLACKLIST") and not payload.force:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail=f"Company '{comp_name}' is blocked by policy: {reason}")

        sb = SupabaseManager().get_client()

        # 1. Ensure company exists
        comp_id = None
        c_name = comp_name

        if c_name:
            c_res = sb.table("companies").upsert({"name": c_name}, on_conflict="name").execute()
            if c_res.data:
                comp_id = c_res.data[0].get("id")
            else:
                fc = sb.table("companies").select("id").eq("name", c_name).limit(1).execute()
                if fc.data:
                    comp_id = fc.data[0].get("id")

        source_jid = f"manual_{int(time.time() * 1000)}"
        apply_url = (payload.apply_url or "").strip() or f"https://manual-job.local/{source_jid}"
        jrd = (payload.jrd_text or "").strip()

        job_payload = {
            "source": "manual",
            "source_job_id": source_jid,
            "title": payload.title.strip(),
            "company_id": comp_id,
            "company_name": c_name,
            "location": payload.location or "Remote",
            "employment_type": payload.employment_type or "Full-time",
            "apply_url": apply_url,
            "jrd_text": jrd,
            "status": "SCRAPED" if len(jrd) > 50 else "INDEXED",
            "metadata": {
                "manual_entry": True,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "target_stage": payload.target_stage
            }
        }
        res = sb.table("job_postings").insert(job_payload).execute()
        if not res.data:
            return {"status": "error", "message": "Failed to create job posting record."}

        new_job = res.data[0]
        actual_id = new_job.get("id")
        stage = (payload.target_stage or "ingest").lower()
        result_details = {}

        if stage == "filter":
            from job_filter_agent.service import JobFilterService
            job_dict = {
                "source": "manual",
                "source_job_id": source_jid,
                "title": payload.title,
                "company_name": c_name,
                "jrd_text": jrd,
                "apply_url": apply_url,
                "metadata": new_job.get("metadata") or {}
            }
            filter_res = JobFilterService().filter_and_record_job(actual_id, job_dict)
            result_details["filter"] = {"decision": filter_res.decision, "reason": filter_res.reason}
        elif stage == "enrichment":
            from job_enrichment_system.service import JobEnrichmentService
            enr_res = JobEnrichmentService().enrich_job(actual_id)
            result_details["enrichment"] = enr_res
        elif stage == "resume":
            from job_resume_tailor_agent.service import ResumeTailorService
            tailor_res = ResumeTailorService().tailor_for_job(actual_id)
            result_details["resume"] = tailor_res
        elif stage == "cold_mail":
            from job_cold_mailer_agent.service import ColdMailerService
            mail_res = ColdMailerService().draft_for_job(actual_id)
            result_details["cold_mail"] = mail_res
        elif stage == "application":
            from shared.queue_manager import ResilientQueueManager
            q_res = ResilientQueueManager().enqueue_application_task(
                job_url=apply_url,
                resume_url=payload.resume_url,
                job_posting_id=actual_id,
                priority=2,
                force=True
            )
            result_details["application"] = {"task_id": q_res.get("task_id")}
        elif stage == "cascade":
            background_tasks.add_task(run_job_cascade, actual_id)
            result_details["cascade"] = "Cascade initiated in background"

        return {
            "status": "success",
            "job_id": actual_id,
            "source_job_id": source_jid,
            "target_stage": stage,
            "details": result_details
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error creating manual job: %s", e)
        return {"status": "error", "message": str(e)}


class DirectApplicationPayload(BaseModel):
    job_url: Optional[str] = None
    portal_url: Optional[str] = None
    job_title: Optional[str] = "Direct Application"
    company_name: Optional[str] = None
    company: Optional[str] = None
    resume_url: Optional[str] = None
    mode: Optional[str] = None
    job_posting_id: Optional[str] = None
    force: Optional[bool] = True


@app.post("/api/application/enqueue-direct")
async def enqueue_direct_application(payload: DirectApplicationPayload):
    """
    Directly enqueues an application task into task_queue for browser execution,
    bypassing prior stages and Filter YES requirements.
    """
    import time
    try:
        from shared.queue_manager import ResilientQueueManager
        from shared.supabase_client import SupabaseManager
        from shared.blocked_companies import evaluate_company_policy
        from shared.application_skip_rules import evaluate_skip

        target_url = (payload.job_url or payload.portal_url or "").strip()
        if not target_url:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail="Either job_url or portal_url is required.")

        comp_name = (payload.company_name or payload.company or "").strip()
        is_blocked, cat, reason = evaluate_company_policy(comp_name)
        if is_blocked and cat == "CURRENT_EMPLOYER" and not payload.force:
            return {"status": "blocked", "category": cat, "message": reason}

        should_skip, skip_reason = evaluate_skip(target_url, "", comp_name)
        if should_skip and not payload.force:
            return {"status": "skipped", "reason": skip_reason}

        sb = SupabaseManager().get_client()
        actual_job_id = payload.job_posting_id

        # If no linked job posting exists, create one for full dashboard visibility
        if not actual_job_id:
            source_jid = f"direct_{int(time.time() * 1000)}"
            comp_id = None
            if comp_name:
                c_res = sb.table("companies").upsert({"name": comp_name}, on_conflict="name").execute()
                if c_res.data:
                    comp_id = c_res.data[0].get("id")

            j_res = sb.table("job_postings").insert({
                "source": "direct_apply",
                "source_job_id": source_jid,
                "title": payload.job_title or "Direct Job Application",
                "company_name": comp_name,
                "company_id": comp_id,
                "apply_url": target_url,
                "status": "PROCESSING",
                "decision": "YES",
                "decision_reason": "DIRECT_MANUAL_APPLY",
                "metadata": {"direct_application": True}
            }).execute()
            if j_res.data:
                actual_job_id = j_res.data[0].get("id")

        queue_mgr = ResilientQueueManager()
        task = queue_mgr.enqueue_application_task(
            job_url=target_url,
            resume_url=payload.resume_url,
            job_posting_id=actual_job_id,
            priority=2,
            mode_override=payload.mode,
            force=payload.force or True
        )
        return {
            "status": "success",
            "task_id": task.get("task_id"),
            "job_url": target_url,
            "job_posting_id": actual_job_id
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error in direct application enqueue: %s", e)
        return {"status": "error", "message": str(e)}


class FilterOverridePayload(BaseModel):
    decision: str  # "YES" or "NO"
    reason: Optional[str] = "MANUAL_OVERRIDE"
    tier: Optional[str] = "Tier 1 MNC"
    notes: Optional[str] = ""


@app.post("/api/jobs/{job_id}/override-filter")
async def override_filter_decision(job_id: str, payload: FilterOverridePayload):
    """
    Manually overrides the AI fit filter decision (YES or NO) for a job posting.
    If YES, publishes job.approved event so downstream stages can proceed.
    """
    try:
        from shared.supabase_client import SupabaseManager
        sb = SupabaseManager().get_client()

        query = sb.table("job_postings").select("id, title, company_name, source_job_id, apply_url").limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()

        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found."}

        actual_id = res.data[0]["id"]
        job_title = res.data[0].get("title", "")
        comp_name = res.data[0].get("company_name", "")
        dec = payload.decision.upper().strip()
        if dec not in ["YES", "NO"]:
            dec = "YES"

        new_status = "READY_FOR_APPLICATION" if dec == "YES" else "FILTER_REJECTED"
        sb.table("job_postings").update({
            "decision": dec,
            "decision_reason": payload.reason or "MANUAL_OVERRIDE",
            "decision_explanation": payload.notes or "Manually overridden by operator in dashboard",
            "matched_tier": payload.tier or "Tier 1 MNC",
            "status": new_status
        }).eq("id", actual_id).execute()

        # If YES, publish to Redis event stream
        if dec == "YES":
            try:
                from shared.redis_event_bus import event_bus, EVENT_JOB_APPROVED
                event_bus.publish(EVENT_JOB_APPROVED, {
                    "job_id": actual_id,
                    "title": job_title,
                    "company": comp_name,
                    "tier": payload.tier or "Tier 1 MNC",
                    "manual_override": True
                })
            except Exception as _bus_ex:
                logger.debug("Redis publish skipped: %s", _bus_ex)

        return {
            "status": "success",
            "job_id": actual_id,
            "decision": dec,
            "decision_reason": payload.reason or "MANUAL_OVERRIDE",
            "tier": payload.tier
        }
    except Exception as e:
        logger.error("Error overriding filter decision for %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


class ManualContactPayload(BaseModel):
    name: str
    email: Optional[str] = None
    headline: Optional[str] = None
    linkedin_url: Optional[str] = None
    role_in_job: Optional[str] = "hiring_team"


@app.post("/api/jobs/{job_id}/manual-contact")
async def add_manual_contact_for_job(job_id: str, payload: ManualContactPayload):
    """
    Manually attaches a recruiter / HR contact to a job, bypassing scraping.
    """
    try:
        from shared.supabase_client import SupabaseManager
        sb = SupabaseManager().get_client()

        query = sb.table("job_postings").select("id, company_id, title, company_name").limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()

        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found."}

        job = res.data[0]
        actual_id = job["id"]
        comp_id = job.get("company_id")

        c_payload = {
            "name": payload.name.strip(),
            "email": (payload.email or "").strip() or None,
            "headline": (payload.headline or "").strip() or None,
            "linkedin_url": (payload.linkedin_url or "").strip() or None,
            "contact_type": "in_house_hr",
            "company_id": comp_id
        }

        if c_payload.get("linkedin_url"):
            c_res = sb.table("contacts").upsert(c_payload, on_conflict="linkedin_url").execute()
        elif c_payload.get("email"):
            c_res = sb.table("contacts").insert(c_payload).execute()
        else:
            c_res = sb.table("contacts").insert(c_payload).execute()

        contact_id = c_res.data[0].get("id") if c_res.data else None
        if contact_id:
            sb.table("job_recruiter_links").upsert({
                "job_posting_id": actual_id,
                "contact_id": contact_id,
                "role_in_job": payload.role_in_job or "hiring_team",
                "is_primary": True
            }, on_conflict="job_posting_id,contact_id").execute()

        # Mark job as enriched
        sb.table("job_postings").update({"is_enriched": True}).eq("id", actual_id).execute()

        # If email is present, emit job.enriched event to Redis
        if c_payload.get("email"):
            try:
                from shared.redis_event_bus import event_bus, EVENT_JOB_ENRICHED
                event_bus.publish(EVENT_JOB_ENRICHED, {
                    "job_id": actual_id,
                    "state": "DONE",
                    "emails_count": 1,
                    "contacts_count": 1
                })
            except Exception as _bus_ex:
                logger.debug("Redis publish skipped: %s", _bus_ex)

        return {"status": "success", "job_id": actual_id, "contact_id": contact_id, "contact": c_payload}
    except Exception as e:
        logger.error("Error adding manual contact for %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


class AttachResumePayload(BaseModel):
    pdf_url: Optional[str] = None
    resume_url: Optional[str] = None
    google_docs_url: Optional[str] = None
    template_name: Optional[str] = "Manual Custom Resume"


@app.post("/api/jobs/{job_id}/attach-resume")
async def attach_custom_resume_for_job(job_id: str, payload: AttachResumePayload):
    """
    Manually attaches a custom resume PDF/Docs link to a job posting.
    """
    try:
        from shared.supabase_client import SupabaseManager
        sb = SupabaseManager().get_client()

        target_pdf = (payload.pdf_url or payload.resume_url or "").strip()
        if not target_pdf:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail="pdf_url or resume_url is required.")

        query = sb.table("job_postings").select("id, title, company_name").limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()

        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found."}

        job = res.data[0]
        actual_id = job["id"]

        r_res = sb.table("tailored_resumes").insert({
            "job_posting_id": actual_id,
            "company_name": job.get("company_name", "Company"),
            "role_title": job.get("title", "Role"),
            "template_name": payload.template_name or "Manual Custom Resume",
            "pdf_url": target_pdf,
            "google_docs_url": (payload.google_docs_url or "").strip() or None,
            "status": "success"
        }).execute()

        sb.table("job_postings").update({"resume_tailored": True}).eq("id", actual_id).execute()
        return {"status": "success", "job_id": actual_id, "resume": r_res.data[0] if r_res.data else {}}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error attaching resume for %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}



def start():
    logger.info("Starting Jobs Dashboard server on http://%s:%d", config.host, config.port)
    uvicorn.run(app, host=config.host, port=config.port)


if __name__ == "__main__":
    start()
