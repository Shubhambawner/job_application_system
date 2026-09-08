"""
Job Enrichment Service.
Orchestrates end-to-end enrichment for job postings:
- Resolves recruiter/HR contact profiles and emails
- Updates Supabase tables: contacts, job_recruiter_links, companies, and job_postings.
"""

import logging
import time
from typing import Dict, Any, List, Optional
from supabase import create_client, Client

from .config import config
from .email_finder import EmailFinder
from .recruiter_scout import RecruiterScout

logger = logging.getLogger("JobEnrichmentService")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


class JobEnrichmentService:
    """Service to enrich job postings with verified recruiter contacts and emails."""

    def __init__(self):
        self.supabase: Optional[Client] = None
        if config.supabase_url and config.supabase_key:
            try:
                self.supabase = create_client(config.supabase_url, config.supabase_key)
            except Exception as e:
                logger.warning("Failed to initialize Supabase client: %s", e)

        self.email_finder = EmailFinder(timeout=config.timeout_seconds)
        self.recruiter_scout = RecruiterScout(timeout=config.timeout_seconds)

    def enrich_job(self, job_id: str) -> Dict[str, Any]:
        """Enriches a single job posting by ID."""
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        res = self.supabase.table("job_postings").select("*, companies(*)").eq("id", job_id).execute()
        if not res.data:
            return {"status": "error", "message": f"Job {job_id} not found"}

        job = res.data[0]
        company_info = job.get("companies") or {}
        company_name = company_info.get("name") or "Unknown"
        company_domain = company_info.get("domain") or ""

        # 1. Fetch existing contacts linked to this job
        links_res = self.supabase.table("job_recruiter_links").select("*, contacts(*)").eq("job_posting_id", job_id).execute()
        existing_links = links_res.data or []

        contacts_to_enrich = []
        for link in existing_links:
            contact = link.get("contacts")
            if contact:
                contacts_to_enrich.append(contact)

        # 2. If no recruiter attached, scout new recruiters
        if not contacts_to_enrich and company_name != "Unknown":
            scouted = self.recruiter_scout.scout_company_recruiters(company_name, max_results=1)
            for sc in scouted:
                # Insert into contacts
                c_payload = {
                    "name": sc.get("name"),
                    "headline": sc.get("headline"),
                    "linkedin_url": sc.get("linkedin_url"),
                    "contact_type": "RECRUITER",
                    "company_id": job.get("company_id")
                }
                c_res = self.supabase.table("contacts").insert(c_payload).execute()
                if c_res.data:
                    new_contact = c_res.data[0]
                    contacts_to_enrich.append(new_contact)
                    # Link to job
                    self.supabase.table("job_recruiter_links").insert({
                        "job_posting_id": job_id,
                        "contact_id": new_contact.get("id"),
                        "role_in_job": "RECRUITER",
                        "is_primary": True
                    }).execute()

        # 3. For each contact, resolve email if missing
        emails_found = 0
        for contact in contacts_to_enrich:
            c_id = contact.get("id")
            c_email = contact.get("email")
            if not c_email:
                res_email = self.email_finder.find_email(
                    linkedin_url=contact.get("linkedin_url"),
                    full_name=contact.get("name"),
                    company=company_name,
                    domain=company_domain
                )
                if res_email and res_email.get("email"):
                    found_email = res_email["email"]
                    self.supabase.table("contacts").update({
                        "email": found_email,
                        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    }).eq("id", c_id).execute()
                    emails_found += 1
                    logger.info("Enriched contact %s (%s) with email: %s", c_id, contact.get("name"), found_email)

        # 4. Mark job as enriched
        self.supabase.table("job_postings").update({
            "is_enriched": True,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }).eq("id", job_id).execute()

        return {
            "status": "success",
            "job_id": job_id,
            "company_name": company_name,
            "contacts_count": len(contacts_to_enrich),
            "emails_found": emails_found
        }

    def process_pending_enrichments(self, limit: int = 10) -> Dict[str, Any]:
        """Pulls and enriches jobs that have not yet been enriched."""
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        # Fetch jobs where is_enriched is false, prioritising approved jobs
        res = self.supabase.table("job_postings").select("id, title, company_id").eq("is_enriched", False).limit(limit).execute()
        jobs = res.data or []
        logger.info("Found %d pending job(s) for enrichment", len(jobs))

        enriched_count = 0
        emails_count = 0
        for job in jobs:
            try:
                res_stat = self.enrich_job(job["id"])
                if res_stat.get("status") == "success":
                    enriched_count += 1
                    emails_count += res_stat.get("emails_found", 0)
            except Exception as e:
                logger.error("Error enriching job %s: %s", job.get("id"), e)

        return {
            "total_processed": len(jobs),
            "enriched": enriched_count,
            "emails_found": emails_count
        }

    def start_daemon(self, poll_interval_seconds: int = 20):
        """Runs continuous pull-based daemon monitoring for jobs needing contact/email enrichment."""
        logger.info("Starting Job Enrichment Agent pull-daemon (poll_interval=%ds)...", poll_interval_seconds)
        while True:
            try:
                stats = self.process_pending_enrichments(limit=10)
                if stats.get("total_processed", 0) > 0:
                    logger.info("Enrichment daemon processed %d jobs (%d enriched, %d emails found)",
                                stats["total_processed"], stats["enriched"], stats["emails_found"])
            except KeyboardInterrupt:
                logger.info("Enrichment daemon interrupted. Exiting.")
                break
            except Exception as e:
                logger.error("Error in enrichment daemon loop: %s", e)
            time.sleep(poll_interval_seconds)
