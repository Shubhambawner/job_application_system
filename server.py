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

    repo = JobRepository()
    source = LinkedInJobSource()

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
        from job_enrichment_system.service import JobEnrichmentService
        enricher = JobEnrichmentService()
        # enrich_job() persists its own success/error state directly to
        # job_postings.metadata.enrichment -- no separate logging needed here.
        result = enricher.enrich_job(job_id)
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
async def tailor_resume_endpoint(job_id: str):
    """Triggers specialized ATS resume tailoring for an approved (YES) job."""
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
        if j.get("decision") != "YES":
            return {"status": "error", "message": f"Job is not approved (decision: {j.get('decision')}). Resume tailoring requires Filter YES."}

        resume_service = ResumeTailorService()
        # tailor_for_job() persists both success and failure directly to
        # tailored_resumes (status='success'/'FAILED') -- no separate logging needed.
        result = resume_service.tailor_for_job(actual_id)
        return result
    except Exception as e:
        logger.error("Error tailoring resume for %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


@app.post("/api/jobs/{job_id}/draft-cold-mail")
async def draft_cold_mail_endpoint(job_id: str):
    """Generates personalized Gmail outreach draft for an approved job with verified recruiter email."""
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
        if j.get("decision") != "YES":
            return {"status": "error", "message": f"Job is not approved (decision: {j.get('decision')}). Cold outreach requires Filter YES."}

        cold_mailer = ColdMailerService()
        # draft_for_job() persists both success and failure directly to
        # cold_email_drafts (status='DRAFTED'/'FAILED') -- no separate logging needed.
        result = cold_mailer.draft_for_job(actual_id)
        return result
    except Exception as e:
        logger.error("Error drafting cold email for %s: %s", job_id, e)
        return {"status": "error", "message": str(e)}


APPLICATION_TERMINAL_STATUSES = ["SUBMITTED", "READY_FOR_REVIEW", "COMPLETED"]


@app.post("/api/jobs/{job_id}/enqueue-application")
async def enqueue_application_endpoint(job_id: str, force: bool = Query(False)):
    """Enqueues approved job into task_queue for CDP browser worker execution. Supports force=True."""
    try:
        from shared.queue_manager import ResilientQueueManager
        from shared.supabase_client import SupabaseManager

        sb = SupabaseManager().get_client()
        query = sb.table("job_postings").select("id, decision, apply_url").limit(1)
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

        if j.get("decision") != "YES":
            return {"status": "error", "message": f"Job is not approved (decision: {j.get('decision')}). Application requires Filter YES."}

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


def start():
    logger.info("Starting Jobs Dashboard server on http://%s:%d", config.host, config.port)
    uvicorn.run(app, host=config.host, port=config.port)


if __name__ == "__main__":
    start()
