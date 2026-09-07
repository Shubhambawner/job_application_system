"""
Job Resume Tailor Service.
Orchestrates resume customization for shortlisted jobs:
- Pulls job postings from Supabase
- Generates tailored resumes based on JD and archetype
- Stores metadata in Supabase `tailored_resumes`
- Updates `job_postings.resume_tailored = TRUE` and `task_queue.resume_url`.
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

    def __init__(self):
        self.supabase: Optional[Client] = None
        if config.supabase_url and config.supabase_key:
            try:
                self.supabase = create_client(config.supabase_url, config.supabase_key)
            except Exception as e:
                logger.warning("Supabase client init failed in ResumeTailorService: %s", e)

        self.engine = ResumeTailorEngine(output_dir=config.output_dir)

    def tailor_for_job(self, job_id: str) -> Dict[str, Any]:
        """Generates a tailored resume for a specific job posting."""
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        res = self.supabase.table("job_postings").select("*, companies(*)").eq("id", job_id).execute()
        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found"}

        job = res.data[0]
        title = job.get("title", "Software Engineer")
        jrd_text = job.get("jrd_text", "")
        company_info = job.get("companies") or {}
        company_name = company_info.get("name") or "Company"

        tailor_result = self.engine.tailor_resume(
            job_title=title,
            company_name=company_name,
            jrd_text=jrd_text
        )

        pdf_path = tailor_result.get("local_pdf_path")
        doc_name = tailor_result.get("doc_name")
        archetype = tailor_result.get("archetype")

        # 1. Insert into Supabase tailored_resumes table
        db_payload = {
            "job_posting_id": job_id,
            "company_name": company_name,
            "role_title": title,
            "template_name": archetype,
            "bracket_replacements": tailor_result.get("bracket_replacements", {}),
            "local_path": pdf_path,
            "pdf_url": pdf_path,
            "metadata": {
                "doc_name": doc_name,
                "tier1_keywords": tailor_result.get("tier1_keywords", [])
            }
        }
        self.supabase.table("tailored_resumes").insert(db_payload).execute()

        # 2. Update job_postings flag
        self.supabase.table("job_postings").update({
            "resume_tailored": True,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }).eq("id", job_id).execute()

        # 3. Update task_queue resume_url if task exists
        try:
            apply_url = job.get("apply_url")
            if apply_url:
                self.supabase.table("task_queue").update({
                    "resume_url": pdf_path
                }).eq("job_url", apply_url).execute()
        except Exception as q_err:
            logger.debug("Task queue update optional: %s", q_err)

        logger.info("Tailored resume completed for %s (%s) -> %s", company_name, title, pdf_path)
        return {
            "status": "success",
            "job_id": job_id,
            "company_name": company_name,
            "archetype": archetype,
            "pdf_path": pdf_path
        }

    def process_pending_jobs(self, limit: int = 5) -> Dict[str, Any]:
        """Finds jobs where resume_tailored is false and tailors resumes."""
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        res = self.supabase.table("job_postings").select("id, title, jrd_text").eq("resume_tailored", False).limit(limit).execute()
        jobs = res.data or []
        logger.info("Found %d job(s) pending resume tailoring", len(jobs))

        tailored_count = 0
        for job in jobs:
            jrd = job.get("jrd_text") or ""
            # Only tailor if job has meaningful JRD text
            if len(jrd) > 50:
                try:
                    res_t = self.tailor_for_job(job["id"])
                    if res_t.get("status") == "success":
                        tailored_count += 1
                except Exception as e:
                    logger.error("Error tailoring resume for job %s: %s", job.get("id"), e)

        return {
            "total_pending": len(jobs),
            "tailored": tailored_count
        }
