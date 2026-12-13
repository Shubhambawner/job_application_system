"""
Job Resume Tailor Pull-Based Service.
Pulls approved jobs from Supabase, deterministically matches archetype and sub-type,
de-templates the selected resume, generates ATS PDF, and records state.
"""

import logging
import time
from pathlib import Path
from typing import Dict, Any, List, Optional
from supabase import create_client, Client

from .config import config
from .tailor_engine import ResumeTailorEngine

logger = logging.getLogger("ResumeTailorService")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


class ResumeTailorService:
    """Service to automatically specialize resumes for approved job postings."""

    def __init__(self, enable_llm_customization: bool = False):
        self.supabase: Optional[Client] = None
        if config.supabase_url and config.supabase_key:
            try:
                self.supabase = create_client(config.supabase_url, config.supabase_key)
            except Exception as e:
                logger.warning("Supabase client init failed in ResumeTailorService: %s", e)

        self.engine = ResumeTailorEngine(
            output_dir=config.output_dir,
            enable_llm_customization=enable_llm_customization
        )

    def tailor_for_job(self, job_id: str, forced_subtype: Optional[str] = None) -> Dict[str, Any]:
        """Generates a tailored resume for a specific job posting."""
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        res = self.supabase.table("job_postings").select("*, companies(*)").eq("id", job_id).execute()
        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found", "retryable": False}

        job = res.data[0]
        title = job.get("title", "Software Engineer")
        jrd_text = job.get("jrd_text") or ""
        company_info = job.get("companies") or {}
        company_name = company_info.get("name") or "Company"

        # Guard: Blocked Company / Current Employer Policy
        try:
            from shared.blocked_companies import evaluate_company_policy
            is_blocked, cat, reason = evaluate_company_policy(company_name)
            if is_blocked and cat in ("CURRENT_EMPLOYER", "BLACKLIST"):
                logger.warning("Resume tailoring skipped for job %s: company '%s' is %s", job_id, company_name, cat)
                return {
                    "status": "blocked",
                    "reason": reason,
                    "retryable": False,
                    "message": f"Resume tailoring skipped: '{company_name}' is {cat} ({reason})"
                }
        except Exception as _e:
            logger.debug("Resume tailoring blocked company check skipped: %s", _e)

        # Idempotency check: prevent duplicate resume tailoring if retry occurs.
        # Only a successful prior attempt counts -- a FAILED row must not be
        # mistaken for "already tailored" (it has no usable pdf_url).
        if job.get("resume_tailored"):
            existing = self.supabase.table("tailored_resumes").select("*").eq("job_posting_id", job_id).eq("status", "success").order("created_at", desc=True).limit(1).execute()
            if existing.data:
                t = existing.data[0]
                logger.info("Job %s already has resume_tailored=True; skipping duplicate tailoring", job_id)
                return {
                    "status": "already_tailored",
                    "subtype": t.get("template_name"),
                    "local_pdf_path": None,
                    "pdf_url": t.get("pdf_url")
                }

        existing = self.supabase.table("tailored_resumes").select("*").eq("job_posting_id", job_id).eq("status", "success").order("created_at", desc=True).limit(1).execute()
        if existing.data:
            self.supabase.table("job_postings").update({"resume_tailored": True}).eq("id", job_id).execute()
            t = existing.data[0]
            logger.info("Found existing tailored resume for job %s; updated status and skipping duplicate tailoring", job_id)
            return {
                "status": "already_tailored",
                "subtype": t.get("template_name"),
                "local_pdf_path": None,
                "pdf_url": t.get("pdf_url")
            }

        if len(jrd_text.strip()) < 20:
            return {
                "status": "skipped",
                "reason": "INSUFFICIENT_JRD_TEXT",
                "retryable": False,
                "message": "Job description text too short for accurate sub-type matching"
            }

        try:
            tailor_result = self.engine.tailor_resume(
                job_title=title,
                company_name=company_name,
                jrd_text=jrd_text,
                forced_subtype=forced_subtype
            )
        except Exception as e:
            logger.error("Transient error tailoring resume for %s: %s", job_id, e)
            try:
                self.supabase.table("tailored_resumes").insert({
                    "job_posting_id": job_id,
                    "company_name": company_name,
                    "role_title": title,
                    "status": "FAILED",
                    "error_message": str(e)[:2000]
                }).execute()
            except Exception as log_err:
                logger.warning("Failed to record failed tailoring attempt for %s: %s", job_id, log_err)
            return {
                "status": "error",
                "reason": "PDF_GENERATION_FAILED",
                "retryable": True,
                "message": str(e)
            }

        doc_name = tailor_result.get("doc_name")
        archetype = tailor_result.get("archetype")
        subtype = tailor_result.get("subtype")

        # 1. Insert into Supabase tailored_resumes table
        edit_url = tailor_result.get("edit_url")
        pdf_url = tailor_result.get("export_pdf_url") or tailor_result.get("pdf_url")
        db_payload = {
            "job_posting_id": job_id,
            "company_name": company_name,
            "role_title": title,
            "template_name": subtype,
            "local_path": None,
            "pdf_url": pdf_url,
            "status": "success",
            "metadata": {
                "doc_name": doc_name,
                "doc_id": tailor_result.get("doc_id"),
                "edit_url": edit_url,
                "pdf_url": pdf_url,
                "export_pdf_url": pdf_url,
                "archetype": archetype,
                "subtype": subtype,
                "subtype_name": tailor_result.get("subtype_name"),
                "confidence": tailor_result.get("confidence"),
                "scores": tailor_result.get("scores"),
                "replacements_applied": tailor_result.get("replacements_applied")
            }
        }
        self.supabase.table("tailored_resumes").insert(db_payload).execute()

        # 2. Update job_postings flag and subtype
        self.supabase.table("job_postings").update({
            "resume_tailored": True,
            "resume_subtype": subtype,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }).eq("id", job_id).execute()

        # 3. Update task_queue resume_url if task exists
        try:
            apply_url = job.get("apply_url")
            if apply_url:
                self.supabase.table("task_queue").update({
                    "resume_url": pdf_url or pdf_path
                }).eq("job_url", apply_url).execute()
        except Exception as q_err:
            logger.debug("Task queue update optional: %s", q_err)

        logger.info("Tailored resume completed for %s (%s) -> sub-type: %s, Google Doc: %s", company_name, title, subtype, edit_url)
        return {
            "status": "success",
            "job_id": job_id,
            "company_name": company_name,
            "archetype": archetype,
            "subtype": subtype,
            "pdf_path": None,
            "pdf_url": pdf_url,
            "edit_url": edit_url,
            "doc_id": tailor_result.get("doc_id"),
            "doc_name": doc_name
        }

    def process_pending_jobs(self, limit: int = 5) -> Dict[str, Any]:
        """Pulls jobs where resume_tailored is false and tailors resumes."""
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        res = self.supabase.table("job_postings").select("id, title, jrd_text").eq("resume_tailored", False).limit(limit).execute()
        jobs = res.data or []
        logger.info("Found %d job(s) pending resume tailoring", len(jobs))

        tailored_count = 0
        skipped_count = 0
        failed_count = 0
        for job in jobs:
            jrd = job.get("jrd_text") or ""
            if len(jrd) > 50:
                try:
                    res_t = self.tailor_for_job(job["id"])
                    if res_t.get("status") == "success":
                        tailored_count += 1
                    elif res_t.get("status") == "skipped":
                        skipped_count += 1
                    else:
                        failed_count += 1
                except Exception as e:
                    logger.error("Error tailoring resume for job %s: %s", job.get("id"), e)
                    failed_count += 1
            else:
                skipped_count += 1

        return {
            "total_pending": len(jobs),
            "tailored": tailored_count,
            "skipped": skipped_count,
            "failed": failed_count
        }

    def start_daemon(self, poll_interval_seconds: int = 15):
        """Runs continuous pull-based daemon monitoring for jobs needing tailored resumes."""
        logger.info("Starting Job Resume Tailor Agent pull-daemon (poll_interval=%ds)...", poll_interval_seconds)
        while True:
            try:
                stats = self.process_pending_jobs(limit=5)
                if stats.get("total_pending", 0) > 0 and stats.get("tailored", 0) > 0:
                    logger.info("Tailor daemon processed %d pending jobs (%d tailored, %d skipped, %d failed)",
                                stats["total_pending"], stats["tailored"], stats["skipped"], stats["failed"])
            except KeyboardInterrupt:
                logger.info("Resume Tailor daemon interrupted. Exiting.")
                break
            except Exception as e:
                logger.error("Error in resume tailor daemon loop: %s", e)
            time.sleep(poll_interval_seconds)
