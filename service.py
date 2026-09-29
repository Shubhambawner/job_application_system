"""
Cold Mailer Pull-Based Service.
Pulls approved jobs with recruiter emails from Supabase,
populates pre-generated templates, creates Gmail drafts, and tracks state.
"""

import logging
import time
from pathlib import Path
from typing import Dict, Any, List, Optional
from supabase import create_client, Client

from .config import config
from .composer import DraftComposer
from .template_store import template_store

# Import shared utilities
import sys
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))
from shared.mail_draft import MailDraftGenerator
from shared.system_mode import get_global_system_mode

logger = logging.getLogger("ColdMailerService")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


class ColdMailerService:
    """Service to automatically generate cold outreach drafts in Gmail."""

    def __init__(self, enable_llm_customization: bool = False):
        self.supabase: Optional[Client] = None
        if config.supabase_url and config.supabase_key:
            try:
                self.supabase = create_client(config.supabase_url, config.supabase_key)
            except Exception as e:
                logger.warning("Supabase client init failed in ColdMailerService: %s", e)

        self.draft_generator = MailDraftGenerator(
            deployment_id_or_url=config.appscript_url,
            auth_token=config.appscript_token
        )
        self.composer = DraftComposer(enable_llm_customization=enable_llm_customization)

    def draft_for_job(self, job_id: str) -> Dict[str, Any]:
        """Composes and generates a Gmail draft for a given job and its recruiter contact."""
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        # 1. Fetch job posting
        res = self.supabase.table("job_postings").select("*, companies(*)").eq("id", job_id).execute()
        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found"}

        job = res.data[0]
        title = job.get("title", "Software Engineer")
        jrd_text = job.get("jrd_text", "")
        company_info = job.get("companies") or {}
        company_name = company_info.get("name") or "Company"

        # Guard: Blocked Company / Current Employer Policy
        try:
            from shared.blocked_companies import evaluate_company_policy
            is_blocked, cat, reason = evaluate_company_policy(company_name)
            if is_blocked and cat in ("CURRENT_EMPLOYER", "BLACKLIST"):
                logger.warning("Cold mail draft skipped for job %s: company '%s' is %s", job_id, company_name, cat)
                return {
                    "status": "blocked",
                    "reason": reason,
                    "retryable": False,
                    "message": f"Cold outreach skipped: '{company_name}' is {cat} ({reason})"
                }
        except Exception as _e:
            logger.debug("Cold mail blocked company check skipped: %s", _e)

        # Idempotency check: prevent duplicate draft generation if retry occurs.
        # Only a successful prior draft counts -- a FAILED row must not be
        # mistaken for an actual existing draft.
        if job.get("cold_mail_drafted"):
            existing = self.supabase.table("cold_email_drafts").select("*").eq("job_posting_id", job_id).eq("status", "DRAFTED").limit(1).execute()
            if existing.data:
                logger.info("Job %s already has cold_mail_drafted=True; skipping duplicate draft", job_id)
                return {"status": "already_drafted", "draft_id": existing.data[0].get("id")}

        existing = self.supabase.table("cold_email_drafts").select("*").eq("job_posting_id", job_id).eq("status", "DRAFTED").limit(1).execute()
        if existing.data:
            self.supabase.table("job_postings").update({"cold_mail_drafted": True}).eq("id", job_id).execute()
            logger.info("Found existing draft for job %s; updated status and skipping duplicate draft", job_id)
            return {"status": "already_drafted", "draft_id": existing.data[0].get("id")}

        # 2. Fetch linked contacts with email
        links_res = self.supabase.table("job_recruiter_links").select("*, contacts(*)").eq("job_posting_id", job_id).execute()
        links = links_res.data or []

        contact = None
        for link in links:
            c = link.get("contacts")
            if c and c.get("email"):
                contact = c
                break

        if not contact:
            return {
                "status": "skipped",
                "reason": "NO_RECRUITER_EMAIL",
                "retryable": False,
                "message": f"No contact with an email address found for job {job_id}"
            }

        recipient_email = contact.get("email")
        recipient_name = contact.get("name", "Hiring Team")
        recipient_headline = contact.get("headline", "")

        # 3. Check for tailored resume attachment
        tailored_res = self.supabase.table("tailored_resumes").select("*").eq("job_posting_id", job_id).order("created_at", desc=True).limit(1).execute()
        resume_path = None
        resume_url = None
        if tailored_res.data:
            t_data = tailored_res.data[0]
            resume_path = t_data.get("local_path")
            resume_url = t_data.get("pdf_url")

        # Fallback to standard resume if tailored not found
        if not resume_path or not Path(resume_path).exists():
            default_resume = WORKSPACE_ROOT / "job_application_agent" / "static" / "resume.pdf"
            if default_resume.exists():
                resume_path = str(default_resume.resolve())

        # 4. Compose personalized email using pre-generated template
        composed = self.composer.compose(
            job_title=title,
            company_name=company_name,
            recipient_name=recipient_name,
            recipient_headline=recipient_headline,
            jrd_text=jrd_text
        )

        template_id = composed["template_id"]

        # 5. Generate Gmail Draft (live Apps Script or abstract layer)
        try:
            draft_res = self.draft_generator.create_draft(
                to_email=recipient_email,
                subject=composed["subject"],
                body_html=composed["body_html"],
                attachment_path=resume_path,
                attachment_url=resume_url,
                attachment_filename=f"Resume_Shubham_Bawner_{company_name}.pdf",
                metadata={"job_posting_id": job_id, "contact_id": contact.get("id"), "template_id": template_id}
            )
        except Exception as draft_err:
            logger.error("Transient error creating draft for %s: %s", job_id, draft_err)
            try:
                self.supabase.table("cold_email_drafts").insert({
                    "job_posting_id": job_id,
                    "contact_id": contact.get("id"),
                    "recipient_email": recipient_email,
                    "recipient_name": recipient_name,
                    "subject": composed["subject"],
                    "status": "FAILED",
                    "error_message": str(draft_err)[:2000]
                }).execute()
            except Exception as log_err:
                logger.warning("Failed to record failed draft attempt for %s: %s", job_id, log_err)
            return {
                "status": "error",
                "reason": "DRAFT_CREATION_FAILED",
                "retryable": True,
                "message": str(draft_err)
            }

        draft_id = draft_res.get("draft_id")

        # 6. Save in Supabase cold_email_drafts
        self.supabase.table("cold_email_drafts").insert({
            "job_posting_id": job_id,
            "contact_id": contact.get("id"),
            "recipient_email": recipient_email,
            "recipient_name": recipient_name,
            "subject": composed["subject"],
            "body_html": composed["body_html"],
            "resume_url": resume_url or resume_path,
            "appscript_draft_id": draft_id,
            "status": "DRAFTED",
            "metadata": {
                "template_id": template_id,
                "template_name": composed["template_name"],
                "mode": draft_res.get("mode"),
                "system_mode": get_global_system_mode()
            }
        }).execute()

        # 7. Update job_postings
        self.supabase.table("job_postings").update({
            "cold_mail_drafted": True,
            "outreach_template": template_id,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }).eq("id", job_id).execute()

        logger.info("Successfully generated cold email draft %s using template '%s' for %s (%s)", draft_id, template_id, company_name, recipient_email)
        return {
            "status": "success",
            "draft_id": draft_id,
            "template_id": template_id,
            "company_name": company_name,
            "recipient_name": recipient_name,
            "recipient_email": recipient_email,
            "subject": composed["subject"],
            "mode": draft_res.get("mode")
        }

    def list_templates(self) -> List[Dict[str, Any]]:
        """Returns all cold outreach templates with metadata (id, name, keywords, subject, body_html)."""
        return template_store.list_templates()

    def get_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        """Returns a single cold outreach template by id."""
        return template_store.get_template(template_id)

    def update_template(self, template_id: str, fields: Dict[str, Any]) -> Dict[str, Any]:
        """Edits a cold outreach template's name/keywords/subject/body_html/is_active."""
        return template_store.update_template(template_id, fields)

    def process_pending_outreach(self, limit: int = 10) -> Dict[str, Any]:
        """Pulls pending jobs needing cold email drafts."""
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        res = self.supabase.table("job_postings").select("id, title, company_id").eq("cold_mail_drafted", False).limit(limit).execute()
        jobs = res.data or []
        logger.info("Found %d job(s) pending cold outreach check", len(jobs))

        drafted_count = 0
        skipped_count = 0
        failed_count = 0
        for job in jobs:
            try:
                res_d = self.draft_for_job(job["id"])
                if res_d.get("status") == "success":
                    drafted_count += 1
                elif res_d.get("status") == "skipped":
                    skipped_count += 1
                else:
                    failed_count += 1
            except Exception as e:
                logger.error("Error creating draft for job %s: %s", job.get("id"), e)
                failed_count += 1

        return {
            "total_checked": len(jobs),
            "drafted": drafted_count,
            "skipped_no_email": skipped_count,
            "failed": failed_count
        }

    def start_daemon(self, poll_interval_seconds: int = 20):
        """Runs continuous pull-based daemon monitoring for jobs needing cold outreach drafts."""
        logger.info("Starting Job Cold Mailer Agent pull-daemon (poll_interval=%ds)...", poll_interval_seconds)
        while True:
            try:
                stats = self.process_pending_outreach(limit=10)
                if stats.get("total_checked", 0) > 0 and stats.get("drafted", 0) > 0:
                    logger.info("Cold Mailer daemon processed %d jobs (%d drafted, %d skipped without email, %d failed)",
                                stats["total_checked"], stats["drafted"], stats["skipped_no_email"], stats["failed"])
            except KeyboardInterrupt:
                logger.info("Cold Mailer daemon interrupted. Exiting.")
                break
            except Exception as e:
                logger.error("Error in cold mailer daemon loop: %s", e)
            time.sleep(poll_interval_seconds)
