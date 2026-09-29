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

        # Guard: Blocked Company / Current Employer Policy
        try:
            from shared.blocked_companies import evaluate_company_policy
            is_blocked, cat, reason = evaluate_company_policy(company_name)
            if is_blocked and cat in ("CURRENT_EMPLOYER", "BLACKLIST"):
                logger.warning("Enrichment skipped for job %s: company '%s' is %s", job_id, company_name, cat)
                return {
                    "status": "blocked",
                    "enrichment_state": "BLOCKED",
                    "reason": reason,
                    "job_id": job_id,
                    "company_name": company_name,
                    "contacts_count": 0,
                    "emails_found": 0
                }
        except Exception as _e:
            logger.debug("Enrichment blocked company check skipped: %s", _e)

        # Idempotency check: only block if the PREVIOUS attempt found contacts + emails (DONE).
        # PARTIAL (contacts but no email), UNKNOWN_COMPANY, NOT_EXPOSED — all re-runnable from dashboard.
        # SCOUT_ERROR is never set as enrichment_attempted=True, so always re-triable.
        job_meta = job.get("metadata") or {}
        enr_info = job_meta.get("enrichment") or {}
        prior_state = enr_info.get("status") or ("DONE" if job.get("is_enriched") else None)
        TERMINAL_STATES = {"DONE"}  # Only truly successful enrichment blocks a re-run
        if prior_state in TERMINAL_STATES:
            logger.info("Job %s already fully enriched (state: %s); skipping duplicate scout", job_id, prior_state)
            return {
                "status": "success",
                "enrichment_state": prior_state,
                "job_id": job_id,
                "company_name": company_name,
                "contacts_count": enr_info.get("contacts_count", 0),
                "emails_found": enr_info.get("emails_found", 0),
                "reason": enr_info.get("reason", "Already enriched")
            }
        # States that allow re-triggering: FAILED, SCOUT_ERROR, NOT_EXPOSED, PARTIAL, UNKNOWN_COMPANY, or no prior attempt

        # 1. Fetch existing contacts linked to this job
        links_res = self.supabase.table("job_recruiter_links").select("*, contacts(*)").eq("job_posting_id", job_id).execute()
        existing_links = links_res.data or []

        contacts_to_enrich = []
        for link in existing_links:
            contact = link.get("contacts")
            if contact:
                contacts_to_enrich.append(contact)

        # 2. If no recruiter attached, scout new recruiters via CDP browser
        scout_error: Optional[str] = None
        if not contacts_to_enrich and company_name != "Unknown":
            try:
                scouted = self.recruiter_scout.scout_company_recruiters(company_name, max_results=1)
                for sc in scouted:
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
                        self.supabase.table("job_recruiter_links").insert({
                            "job_posting_id": job_id,
                            "contact_id": new_contact.get("id"),
                            "role_in_job": "RECRUITER",
                            "is_primary": True
                        }).execute()
            except RuntimeError as e:
                scout_error = str(e)
                logger.error("Scout error for job %s: %s", job_id, scout_error)

        # If scout itself errored (CDP down, browser crash, etc.) — write SCOUT_ERROR and
        # do NOT set enrichment_attempted=True so the next trigger retries from scratch.
        if scout_error:
            run_entry = {
                "status": "SCOUT_ERROR",
                "contacts_count": 0,
                "emails_found": 0,
                "reason": scout_error,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            }
            job_meta["enrichment"] = run_entry
            # Preserve full run history for the right-panel multi-run tabs
            history = job_meta.get("enrichment_history") or []
            history.append({**run_entry, "run_number": len(history) + 1})
            job_meta["enrichment_history"] = history
            # Intentionally NOT setting job_meta["enrichment_attempted"] = True
            self.supabase.table("job_postings").update({
                "is_enriched": False,
                "metadata": job_meta,
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            }).eq("id", job_id).execute()
            logger.warning("Job %s marked as SCOUT_ERROR (re-triggerable)", job_id)
            return {
                "status": "error",
                "enrichment_state": "SCOUT_ERROR",
                "job_id": job_id,
                "company_name": company_name,
                "contacts_count": 0,
                "emails_found": 0,
                "reason": scout_error
            }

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

        # 4. Classify exact enrichment outcome
        if emails_found > 0:
            enrichment_state = "DONE"
            reason = f"Enrichment successful: {len(contacts_to_enrich)} contact(s) linked and {emails_found} email(s) found"
            is_enriched_flag = True
        elif len(contacts_to_enrich) > 0:
            enrichment_state = "PARTIAL"
            reason = f"Partial discovery: {len(contacts_to_enrich)} contact(s) linked, but no verified email found"
            is_enriched_flag = False
        elif company_name == "Unknown":
            enrichment_state = "UNKNOWN_COMPANY"
            reason = "Company name unknown; cannot scout contacts"
            is_enriched_flag = False
        else:
            enrichment_state = "NOT_EXPOSED"
            reason = f"No public recruiters/HR contacts found online for '{company_name}'"
            is_enriched_flag = False

        # 5. Record metadata & update is_enriched flag.
        # enrichment_attempted=True marks terminal states (DONE/PARTIAL/NOT_EXPOSED/UNKNOWN_COMPANY)
        # so they are not re-queued by the daemon. SCOUT_ERROR is handled above and never reaches here.
        run_entry = {
            "status": enrichment_state,
            "contacts_count": len(contacts_to_enrich),
            "emails_found": emails_found,
            "reason": reason,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }
        job_meta["enrichment"] = run_entry
        # Preserve full run history for right-panel multi-run tabs
        history = job_meta.get("enrichment_history") or []
        history.append({**run_entry, "run_number": len(history) + 1})
        job_meta["enrichment_history"] = history
        job_meta["enrichment_attempted"] = True  # Only set for true terminal outcomes

        self.supabase.table("job_postings").update({
            "is_enriched": is_enriched_flag,
            "metadata": job_meta,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }).eq("id", job_id).execute()

        logger.info("Job %s enrichment result: [%s] -> %s", job_id, enrichment_state, reason)

        return {
            "status": "success",
            "enrichment_state": enrichment_state,
            "job_id": job_id,
            "company_name": company_name,
            "contacts_count": len(contacts_to_enrich),
            "emails_found": emails_found,
            "reason": reason
        }


    def process_pending_enrichments(self, limit: int = 10) -> Dict[str, Any]:
        """
        Pulls and enriches jobs that have been approved by the filter (decision == 'YES'),
        have not yet been fully enriched (is_enriched == False), and have not been previously exhausted.
        """
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        # Fetch approved jobs needing recruiter & email discovery
        res = (
            self.supabase.table("job_postings")
            .select("id, title, company_id, metadata, decision, is_enriched")
            .eq("decision", "YES")
            .eq("is_enriched", False)
            .limit(limit * 3)
            .execute()
        )
        approved_jobs = res.data or []

        # Filter: skip jobs where enrichment already reached a terminal outcome
        # (enrichment_attempted=True). SCOUT_ERROR jobs do NOT have this flag set,
        # so they naturally reappear here and will be retried automatically.
        jobs = [
            j for j in approved_jobs
            if not (j.get("metadata") or {}).get("enrichment_attempted")
        ][:limit]


        logger.info("Found %d pending approved job(s) for recruiter/email enrichment", len(jobs))

        enriched_count = 0
        emails_count = 0
        for job in jobs:
            try:
                res_stat = self.enrich_job(job["id"])
                if res_stat.get("status") == "success":
                    if res_stat.get("enrichment_state") == "DONE":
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
