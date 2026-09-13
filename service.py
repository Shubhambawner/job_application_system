"""
Dashboard Data Aggregation Service.
Pulls and manages consolidated data across all 7 agent systems via Supabase.
"""

import logging
from typing import Dict, Any, List, Optional
from supabase import create_client, Client
from .config import config

logger = logging.getLogger("DashboardService")


class DashboardDataService:
    """Consolidates cross-agent system states from Supabase."""

    def __init__(self):
        self.supabase: Optional[Client] = None
        if config.supabase_url and config.supabase_key:
            try:
                self.supabase = create_client(config.supabase_url, config.supabase_key)
            except Exception as e:
                logger.warning("Supabase client init failed in DashboardDataService: %s", e)

    def get_summary_stats(self) -> Dict[str, Any]:
        """Calculates end-to-end pipeline metrics."""
        if not self.supabase:
            return {"error": "Supabase client unconfigured"}

        try:
            # 1. Total Job Postings
            jobs_res = self.supabase.table("job_postings").select("id, decision, is_enriched, resume_tailored, cold_mail_drafted").execute()
            jobs = jobs_res.data or []
            total_jobs = len(jobs)
            approved_yes = sum(1 for j in jobs if j.get("decision") == "YES")
            rejected_no = sum(1 for j in jobs if j.get("decision") == "NO")
            pending_eval = sum(1 for j in jobs if not j.get("decision"))
            enriched_jobs = sum(1 for j in jobs if j.get("is_enriched"))
            resumes_tailored = sum(1 for j in jobs if j.get("resume_tailored"))
            cold_drafted = sum(1 for j in jobs if j.get("cold_mail_drafted"))

            # 2. Contacts & Emails
            contacts_res = self.supabase.table("contacts").select("id, email").execute()
            contacts = contacts_res.data or []
            total_contacts = len(contacts)
            contacts_with_email = sum(1 for c in contacts if c.get("email"))

            # 3. Application Tasks
            tasks_res = self.supabase.table("tasks").select("id, status, duration_seconds, cost_usd").execute()
            tasks = tasks_res.data or []
            total_tasks = len(tasks)
            ready_review = sum(1 for t in tasks if t.get("status") == "READY_FOR_REVIEW")
            submitted = sum(1 for t in tasks if t.get("status") == "SUBMITTED")
            blocked = sum(1 for t in tasks if str(t.get("status", "")).startswith("BLOCKED"))

            # 4. Task Queue
            queue_res = self.supabase.table("task_queue").select("id, status").execute()
            queue = queue_res.data or []
            queued_count = sum(1 for q in queue if q.get("status") == "QUEUED")
            processing_count = sum(1 for q in queue if q.get("status") == "PROCESSING")

            return {
                "jobs": {
                    "total": total_jobs,
                    "approved_yes": approved_yes,
                    "rejected_no": rejected_no,
                    "pending_evaluation": pending_eval,
                    "enriched": enriched_jobs,
                    "resumes_tailored": resumes_tailored,
                    "cold_drafts_created": cold_drafted
                },
                "contacts": {
                    "total": total_contacts,
                    "with_email": contacts_with_email
                },
                "applications": {
                    "total": total_tasks,
                    "ready_for_review": ready_review,
                    "submitted": submitted,
                    "blocked": blocked,
                    "queued_in_queue": queued_count,
                    "processing": processing_count
                }
            }
        except Exception as e:
            logger.error("Error calculating summary stats: %s", e)
            return {"error": str(e)}

    def get_jobs(self, limit: int = 50, decision: Optional[str] = None) -> List[Dict[str, Any]]:
        """Fetches jobs list with linked companies, hiring agencies, and recruiter contacts."""
        if not self.supabase:
            return []
        query = self.supabase.table("job_postings").select(
            "*, companies(*), hiring_agencies(*), job_recruiter_links(*, contacts(*))"
        ).order("created_at", desc=True).limit(limit)
        if decision:
            query = query.eq("decision", decision)
        res = query.execute()
        return res.data or []

    def get_job_by_id(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Fetches single job with full JD, company info, hiring agency, and recruiter links."""
        if not self.supabase:
            return None
        query = self.supabase.table("job_postings").select(
            "*, companies(*), hiring_agencies(*), job_recruiter_links(*, contacts(*))"
        ).limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()
        return res.data[0] if res.data else None

    def get_contacts(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Fetches recruiter contacts."""
        if not self.supabase:
            return []
        res = self.supabase.table("contacts").select("*, companies(name)").order("created_at", desc=True).limit(limit).execute()
        return res.data or []

    def get_tailored_resumes(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Fetches tailored resumes list."""
        if not self.supabase:
            return []
        res = self.supabase.table("tailored_resumes").select("*").order("created_at", desc=True).limit(limit).execute()
        return res.data or []

    def get_cold_drafts(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Fetches generated cold email drafts."""
        if not self.supabase:
            return []
        res = self.supabase.table("cold_email_drafts").select("*").order("created_at", desc=True).limit(limit).execute()
        return res.data or []

    def get_application_tasks(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Fetches autonomous application tasks with artifacts."""
        if not self.supabase:
            return []
        res = self.supabase.table("tasks").select("*, task_artifacts(*)").order("created_at", desc=True).limit(limit).execute()
        return res.data or []

    def get_cold_mail_templates(self) -> List[Dict[str, Any]]:
        """Fetches cold outreach templates with metadata."""
        from job_cold_mailer_agent.template_store import template_store
        return template_store.list_templates()

    def get_cold_mail_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        """Fetches a single cold outreach template by id."""
        from job_cold_mailer_agent.template_store import template_store
        return template_store.get_template(template_id)

    def update_cold_mail_template(self, template_id: str, fields: Dict[str, Any]) -> Dict[str, Any]:
        """Edits a cold outreach template's name/keywords/subject/body_html/is_active."""
        from job_cold_mailer_agent.template_store import template_store
        return template_store.update_template(template_id, fields)
