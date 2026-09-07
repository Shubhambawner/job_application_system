"""
Cold Mailer Service.
Orchestrates outreach drafting for shortlisted jobs:
- Pulls jobs and contacts with emails from Supabase
- Attaches tailored resume if available
- Invokes shared/mail_draft_generate.py to create Gmail draft
- Stores draft record in Supabase `cold_email_drafts`
- Sets `job_postings.cold_mail_drafted = TRUE`.
"""

import logging
import time
from pathlib import Path
from typing import Dict, Any, List, Optional
from supabase import create_client, Client

from .config import config
from .composer import DraftComposer

# Import shared mail draft generator
import sys
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))
from shared.mail_draft_generate import MailDraftGenerator

logger = logging.getLogger("ColdMailerService")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


class ColdMailerService:
    """Service to automatically generate cold outreach drafts in Gmail."""

    def __init__(self):
        self.supabase: Optional[Client] = None
        if config.supabase_url and config.supabase_key:
            try:
                self.supabase = create_client(config.supabase_url, config.supabase_key)
            except Exception as e:
                logger.warning("Supabase client init failed in ColdMailerService: %s", e)

        self.draft_generator = MailDraftGenerator(
            endpoint_url=config.appscript_url,
            auth_token=config.appscript_token
        )
        self.composer = DraftComposer()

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

        # 4. Compose personalized email
        composed = self.composer.compose(
            job_title=title,
            company_name=company_name,
            recipient_name=recipient_name,
            recipient_headline=recipient_headline,
            jrd_text=jrd_text
        )

        # 5. Generate Gmail Draft (live Apps Script or abstract layer)
        draft_res = self.draft_generator.create_draft(
            to_email=recipient_email,
            subject=composed["subject"],
            body_html=composed["body_html"],
            attachment_path=resume_path,
            attachment_url=resume_url,
            attachment_filename=f"Resume_Shubham_Bawner_{company_name}.pdf",
            metadata={"job_posting_id": job_id, "contact_id": contact.get("id")}
        )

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
                "archetype": composed["archetype"],
                "mode": draft_res.get("mode")
            }
        }).execute()

        # 7. Mark job_postings
        self.supabase.table("job_postings").update({
            "cold_mail_drafted": True,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }).eq("id", job_id).execute()

        logger.info("Successfully generated cold email draft %s for %s (%s) -> %s", draft_id, company_name, recipient_name, recipient_email)
        return {
            "status": "success",
            "draft_id": draft_id,
            "company_name": company_name,
            "recipient_name": recipient_name,
            "recipient_email": recipient_email,
            "subject": composed["subject"],
            "mode": draft_res.get("mode")
        }

    def process_pending_outreach(self, limit: int = 10) -> Dict[str, Any]:
        """Processes jobs that need cold email drafts."""
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        res = self.supabase.table("job_postings").select("id, title, company_id").eq("cold_mail_drafted", False).limit(limit).execute()
        jobs = res.data or []
        logger.info("Found %d job(s) pending cold outreach check", len(jobs))

        drafted_count = 0
        skipped_count = 0
        for job in jobs:
            try:
                res_d = self.draft_for_job(job["id"])
                if res_d.get("status") == "success":
                    drafted_count += 1
                elif res_d.get("status") == "skipped":
                    skipped_count += 1
            except Exception as e:
                logger.error("Error creating draft for job %s: %s", job.get("id"), e)

        return {
            "total_checked": len(jobs),
            "drafted": drafted_count,
            "skipped_no_email": skipped_count
        }
