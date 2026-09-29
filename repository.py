import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from .models import (
    CompanyData,
    HiringAgencyData,
    ContactData,
    ScrapedJobSummary,
    ScrapedJobDetail,
)
from .config import config

logger = logging.getLogger(__name__)


class JobRepository:
    """
    Supabase-native storage repository for the Job Search System.
    All indexing, detail enrichment, deduplication, search configs,
    and state tracking are managed directly in Supabase Postgres.
    """

    def __init__(self):
        self.supabase = None
        if config.supabase_url and config.supabase_key:
            try:
                from supabase import create_client
                self.supabase = create_client(config.supabase_url, config.supabase_key)
            except Exception as e:
                logger.error("Failed to initialize Supabase client: %s", e)
        else:
            logger.warning("SUPABASE_URL or SUPABASE_KEY is missing.")

    def has_job(self, source: str, job_id: str) -> bool:
        """Returns True if the job has already been indexed in Supabase."""
        if not self.supabase:
            return False
        try:
            res = (
                self.supabase.table("job_postings")
                .select("id")
                .eq("source", source)
                .eq("source_job_id", str(job_id))
                .limit(1)
                .execute()
            )
            return bool(res.data)
        except Exception as e:
            logger.error("Error checking has_job for %s:%s -> %s", source, job_id, e)
            return False

    def list_unprocessed_jobs(self, limit: int = 25) -> List[Dict[str, Any]]:
        """Returns jobs that have status INDEXED and need detail enrichment."""
        if not self.supabase:
            return []
        try:
            res = (
                self.supabase.table("job_postings")
                .select("*")
                .eq("status", "INDEXED")
                .limit(limit)
                .execute()
            )
            return res.data or []
        except Exception as e:
            logger.error("Error listing unprocessed jobs: %s", e)
            return []

    def save_job_summary(self, summary: ScrapedJobSummary, source: str = "linkedin") -> None:
        """Upserts Stage 1 index scraped job to Supabase."""
        if not self.supabase:
            logger.warning("Supabase not available; skipping save_job_summary")
            return

        try:
            comp_id = None
            if summary.company_name and summary.company_name != "Unknown Company":
                c_res = (
                    self.supabase.table("companies")
                    .upsert({
                        "name": summary.company_name,
                        "logo_url": summary.logo_url
                    }, on_conflict="name")
                    .execute()
                )
                if c_res.data:
                    comp_id = c_res.data[0].get("id")
                else:
                    fc = (
                        self.supabase.table("companies")
                        .select("id")
                        .eq("name", summary.company_name)
                        .limit(1)
                        .execute()
                    )
                    if fc.data:
                        comp_id = fc.data[0].get("id")

            # Check existing status to avoid overwriting SCRAPED / ready status
            existing_res = (
                self.supabase.table("job_postings")
                .select("status")
                .eq("source", source)
                .eq("source_job_id", str(summary.job_id))
                .limit(1)
                .execute()
            )
            status = existing_res.data[0].get("status") if existing_res.data else "INDEXED"

            # Check blocked company policy
            try:
                from shared.blocked_companies import evaluate_company_policy
                is_blocked, policy_cat, block_reason = evaluate_company_policy(summary.company_name)
                if is_blocked and policy_cat == "CURRENT_EMPLOYER":
                    status = "EXCLUDED_CURRENT_EMPLOYER"
                elif is_blocked and policy_cat == "BLACKLIST":
                    status = "EXCLUDED_BLACKLIST"
            except Exception:
                pass

            payload = {
                "source": source,
                "source_job_id": str(summary.job_id),
                "title": summary.title,
                "company_id": comp_id,
                "company_name": summary.company_name,
                "location": summary.location,
                "apply_type": "easy_apply" if summary.easy_apply else "external",
                "apply_url": f"https://www.linkedin.com/jobs/view/{summary.job_id}/",
                "posted_time_raw": summary.posted_relative,
                "status": status,
                "metadata": summary.raw_data or {}
            }
            self.supabase.table("job_postings").upsert(payload, on_conflict="source,source_job_id").execute()
        except Exception as e:
            logger.error("Supabase summary sync error for job %s: %s", summary.job_id, e)

    def _append_scrape_run(self, source: str, source_job_id: str, run_entry: dict) -> None:
        """Appends a scrape run entry (success or error) to metadata.scrape_history on the job_postings row."""
        if not self.supabase:
            return
        try:
            from datetime import datetime, timezone
            sid = str(source_job_id)
            res = None
            cols = "id, metadata, jrd_text, created_at, source, title, company_name, location, status"
            if "-" in sid and len(sid) > 20:
                res = self.supabase.table("job_postings").select(cols).eq("id", sid).limit(1).execute()
            if not res or not res.data:
                res = self.supabase.table("job_postings").select(cols).eq("source_job_id", sid).limit(1).execute()
            if not res or not res.data:
                res = self.supabase.table("job_postings").select(cols).eq("source", source).eq("source_job_id", sid).limit(1).execute()
            if not res or not res.data:
                logger.warning("Could not find job to append scrape run: %s/%s", source, source_job_id)
                return

            row = res.data[0]
            target_id = row.get("id")
            meta = row.get("metadata") or {}
            history = meta.get("scrape_history") or []

            # If history is empty but this job was already scraped before, seed the initial scrape as Run 1
            existing_jrd = (row.get("jrd_text") or "").strip()
            if not history and (len(existing_jrd) > 50 or row.get("status") == "SCRAPED"):
                history.append({
                    "run_number": 1,
                    "timestamp": row.get("created_at") or datetime.now(timezone.utc).isoformat(),
                    "status": "SCRAPED",
                    "char_count": len(existing_jrd),
                    "word_count": len(existing_jrd.split()),
                    "source": row.get("source", source),
                    "title": row.get("title"),
                    "company": row.get("company_name"),
                    "location": row.get("location"),
                })

            run_entry["run_number"] = len(history) + 1
            run_entry.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
            history.append(run_entry)
            meta["scrape_history"] = history
            self.supabase.table("job_postings").update({"metadata": meta}).eq("id", target_id).execute()
        except Exception as e:
            logger.error("Failed to append scrape run for job %s/%s: %s", source, source_job_id, e)

    def save_job_detail(self, detail: ScrapedJobDetail) -> None:
        """Upserts Stage 2 full detail scraped jobs with JD text, companies, agencies, and contacts to Supabase."""
        if not self.supabase:
            logger.warning("Supabase not available; skipping save_job_detail")
            return

        try:
            # 1. Company
            comp_id = None
            if detail.company and detail.company.name:
                c_res = (
                    self.supabase.table("companies")
                    .upsert({
                        "name": detail.company.name,
                        "website_url": detail.company.url,
                        "domain": detail.company.domain,
                        "logo_url": detail.company.logo_url
                    }, on_conflict="name")
                    .execute()
                )
                if c_res.data:
                    comp_id = c_res.data[0].get("id")
                else:
                    fetch_c = (
                        self.supabase.table("companies")
                        .select("id")
                        .eq("name", detail.company.name)
                        .limit(1)
                        .execute()
                    )
                    if fetch_c.data:
                        comp_id = fetch_c.data[0].get("id")

            # 2. Hiring Agency
            agency_id = None
            if detail.agency and detail.agency.name:
                a_res = (
                    self.supabase.table("hiring_agencies")
                    .upsert({
                        "name": detail.agency.name,
                        "website_url": detail.agency.url,
                        "domain": detail.agency.domain
                    }, on_conflict="name")
                    .execute()
                )
                if a_res.data:
                    agency_id = a_res.data[0].get("id")

            # 3. Job Posting
            # Read existing metadata first so scrape_history / enrichment_history survive re-scrapes.
            # Without this, every upsert would overwrite metadata with detail.metadata (LinkedIn raw),
            # blowing away all accumulated run history.
            existing_meta = {}
            existing_jrd = ""
            existing_created_at = None
            try:
                ex_res = (
                    self.supabase.table("job_postings")
                    .select("metadata, jrd_text, created_at")
                    .eq("source", detail.source)
                    .eq("source_job_id", str(detail.job_id))
                    .limit(1)
                    .execute()
                )
                if ex_res.data:
                    existing_meta = ex_res.data[0].get("metadata") or {}
                    existing_jrd = (ex_res.data[0].get("jrd_text") or "").strip()
                    existing_created_at = ex_res.data[0].get("created_at")
            except Exception:
                pass  # If read fails, just proceed with blank

            # If existing job had JRD text but no scrape_history, preserve existing JRD as Run 1
            history = existing_meta.get("scrape_history") or []
            if not history and len(existing_jrd) > 50:
                from datetime import datetime, timezone
                history.append({
                    "run_number": 1,
                    "timestamp": existing_created_at or datetime.now(timezone.utc).isoformat(),
                    "status": "SCRAPED",
                    "char_count": len(existing_jrd),
                    "word_count": len(existing_jrd.split()),
                    "source": detail.source,
                    "title": detail.title,
                    "company": detail.company.name if detail.company else None,
                    "location": detail.location,
                })
                existing_meta["scrape_history"] = history

            # Merge: existing history fields take precedence over new detail.metadata (LinkedIn raw)
            merged_meta = {**(detail.metadata or {}), **{
                k: v for k, v in existing_meta.items()
                if k in ("scrape_history", "enrichment_history", "enrichment", "enrichment_attempted",
                         "filter_history", "filter_error")
            }}

            job_payload = {
                "source": detail.source,
                "source_job_id": str(detail.job_id),
                "title": detail.title,
                "company_id": comp_id,
                "company_name": detail.company.name,
                "agency_id": agency_id,
                "location": detail.location,
                "workplace_type": detail.workplace_type,
                "employment_type": detail.employment_type,
                "apply_type": "easy_apply" if detail.easy_apply else "external",
                "apply_url": detail.apply_url or f"https://www.linkedin.com/jobs/view/{detail.job_id}/",
                "posted_time_raw": detail.posted_time_raw,
                "applicant_count": detail.applicant_count,
                "jrd_text": detail.jrd_text,
                "jrd_html": detail.jrd_html,
                "status": "SCRAPED",
                "metadata": merged_meta,
                "last_scrape_error": None,
                "last_scrape_error_at": None
            }
            j_res = (
                self.supabase.table("job_postings")
                .upsert(job_payload, on_conflict="source,source_job_id")
                .execute()
            )
            job_db_id = j_res.data[0].get("id") if j_res.data else None
            if not job_db_id:
                fj = (
                    self.supabase.table("job_postings")
                    .select("id")
                    .eq("source", detail.source)
                    .eq("source_job_id", str(detail.job_id))
                    .limit(1)
                    .execute()
                )
                if fj.data:
                    job_db_id = fj.data[0].get("id")

            # 4. Contacts & Recruiter Links
            for contact in detail.contacts:
                c_payload = {
                    "name": contact.name,
                    "headline": contact.headline,
                    "avatar_url": contact.avatar_url,
                    "contact_type": contact.contact_type or "in_house_hr",
                    "company_id": comp_id
                }
                if contact.linkedin_url:
                    c_payload["linkedin_url"] = contact.linkedin_url
                    c_res = (
                        self.supabase.table("contacts")
                        .upsert(c_payload, on_conflict="linkedin_url")
                        .execute()
                    )
                else:
                    c_res = self.supabase.table("contacts").insert(c_payload).execute()

                contact_db_id = c_res.data[0].get("id") if c_res.data else None
                if job_db_id and contact_db_id:
                    self.supabase.table("job_recruiter_links").upsert({
                        "job_posting_id": job_db_id,
                        "contact_id": contact_db_id,
                        "role_in_job": contact.role_in_job or "hiring_team"
                    }, on_conflict="job_posting_id,contact_id").execute()

            # 5. Emit event to Redis stream for downstream event-driven pipeline
            if job_db_id:
                try:
                    from shared.blocked_companies import is_hard_blocked_company
                    c_name = detail.company.name if detail.company else ""
                    if is_hard_blocked_company(c_name):
                        logger.info("Job %s belongs to blocked company '%s'; skipping Redis event publish.", job_db_id, c_name)
                    else:
                        from shared.redis_event_bus import event_bus, EVENT_JOB_SCRAPED
                        event_bus.publish(EVENT_JOB_SCRAPED, {
                            "job_id": job_db_id,
                            "source_job_id": str(detail.job_id),
                            "title": detail.title,
                            "company": c_name
                        })
                except Exception as ex:
                    logger.debug("Redis event publish skipped/failed: %s", ex)

            logger.info("Successfully scraped and saved job %s (%s at %s) to Supabase", detail.job_id, detail.title, detail.company.name)
            # Record this successful scrape run in scrape_history for right-panel multi-run telemetry
            self._append_scrape_run(detail.source, str(detail.job_id), {
                "status": "SCRAPED",
                "char_count": len(detail.jrd_text or ""),
                "word_count": len((detail.jrd_text or "").split()),
                "source": detail.source,
                "title": detail.title,
                "company": detail.company.name if detail.company else None,
                "location": detail.location,
                "employment_type": detail.employment_type,
                "contacts_count": len(detail.contacts)
            })
        except Exception as e:
            logger.error("Supabase detail sync error for job %s: %s", detail.job_id, e)

    def mark_scrape_error(self, source: str, source_job_id: str, message: str) -> None:
        """
        Records a failed scrape attempt directly on the job_postings row, so a
        failed re-scrape is visible in the dashboard instead of only living in
        the HTTP response. Does not touch jrd_text/status -- a failed scrape
        must never overwrite previously-scraped content.
        """
        if not self.supabase:
            return
        try:
            from datetime import datetime, timezone
            sid = str(source_job_id)
            if "-" in sid and len(sid) > 20:
                self.supabase.table("job_postings").update({
                    "last_scrape_error": message[:2000],
                    "last_scrape_error_at": datetime.now(timezone.utc).isoformat()
                }).eq("id", sid).execute()
            else:
                self.supabase.table("job_postings").update({
                    "last_scrape_error": message[:2000],
                    "last_scrape_error_at": datetime.now(timezone.utc).isoformat()
                }).eq("source_job_id", sid).execute()
        except Exception as e:
            logger.error("Failed to record scrape error for job %s/%s: %s", source, source_job_id, e)
        # Also append to scrape_history so the right-panel shows this failed run
        self._append_scrape_run(source, source_job_id, {
            "status": "FAILED",
            "error_message": message[:2000],
        })

    def get_source_state(self, source_name: str) -> Dict[str, Any]:
        """Returns scraper state checkpoint from Supabase."""
        default_state = {"cursor_offset": 0, "last_polled_at": None, "seen_job_ids": []}
        if not self.supabase:
            return default_state
        try:
            res = (
                self.supabase.table("source_states")
                .select("*")
                .eq("source_name", source_name)
                .limit(1)
                .execute()
            )
            if res.data:
                return res.data[0]
        except Exception as e:
            logger.debug("Failed to fetch source state for %s: %s", source_name, e)
        return default_state

    def update_source_state(self, source_name: str, state_update: Dict[str, Any]) -> None:
        """Updates scraper state checkpoint in Supabase."""
        if not self.supabase:
            return
        try:
            payload = {
                "source_name": source_name,
                **state_update,
                "updated_at": datetime.utcnow().isoformat()
            }
            self.supabase.table("source_states").upsert(payload, on_conflict="source_name").execute()
        except Exception as e:
            logger.error("Failed to update source state for %s: %s", source_name, e)

    def get_search_configs(self) -> List[Dict[str, Any]]:
        """Load registered search filter polling configs from Supabase."""
        if not self.supabase:
            return []
        try:
            res = self.supabase.table("source_poll_configs").select("*").execute()
            configs = []
            for r in (res.data or []):
                configs.append({
                    "id": r.get("config_id") or str(r.get("id")),
                    "name": r.get("name") or r.get("config_id") or r.get("source_name"),
                    "source": r.get("source_name", "linkedin"),
                    "search_url": r.get("search_url"),
                    "poll_interval_minutes": r.get("cron_interval_minutes", 60),
                    "max_pages": r.get("max_pages", 1),
                    "auto_enrich": r.get("auto_enrich", True),
                    "max_enrich_per_run": r.get("max_enrich_per_run", 25),
                    "enabled": r.get("is_active", True),
                    "last_polled_at": r.get("last_polled_at"),
                    "total_jobs_scraped": r.get("total_jobs_scraped", 0),
                })
            return configs
        except Exception as e:
            logger.error("Failed to load search configs from Supabase: %s", e)
            return []

    def save_search_configs(self, configs: List[Dict[str, Any]]) -> None:
        """Save registered search filter polling configs to Supabase."""
        if not self.supabase:
            return
        for cfg in configs:
            try:
                payload = {
                    "config_id": cfg.get("id"),
                    "name": cfg.get("name"),
                    "source_name": cfg.get("source", "linkedin"),
                    "search_url": cfg.get("search_url"),
                    "cron_interval_minutes": cfg.get("poll_interval_minutes", 60),
                    "max_pages": cfg.get("max_pages", 1),
                    "auto_enrich": cfg.get("auto_enrich", True),
                    "max_enrich_per_run": cfg.get("max_enrich_per_run", 25),
                    "is_active": cfg.get("enabled", True),
                    "last_polled_at": cfg.get("last_polled_at"),
                    "total_jobs_scraped": cfg.get("total_jobs_scraped", 0),
                    "updated_at": datetime.utcnow().isoformat()
                }
                self.supabase.table("source_poll_configs").upsert(payload, on_conflict="config_id").execute()
            except Exception as e:
                logger.error("Failed to save search config %s to Supabase: %s", cfg.get("id"), e)

    def update_search_config_poll_time(self, config_id: str, jobs_scraped_count: int = 0) -> None:
        """Updates last_polled_at timestamp and job count for a specific search config."""
        if not self.supabase:
            return
        try:
            res = (
                self.supabase.table("source_poll_configs")
                .select("total_jobs_scraped")
                .eq("config_id", config_id)
                .limit(1)
                .execute()
            )
            cur_count = (res.data[0].get("total_jobs_scraped") or 0) if res.data else 0
            self.supabase.table("source_poll_configs").update({
                "last_polled_at": datetime.utcnow().isoformat(),
                "total_jobs_scraped": cur_count + jobs_scraped_count,
                "updated_at": datetime.utcnow().isoformat()
            }).eq("config_id", config_id).execute()
        except Exception as e:
            logger.error("Failed to update poll time for config %s: %s", config_id, e)

    def sync_all_to_supabase(self) -> Dict[str, int]:
        """Returns count of active entities in Supabase (all operations are live in DB)."""
        stats = {"companies": 0, "contacts": 0, "jobs": 0}
        if not self.supabase:
            return stats
        try:
            c_res = self.supabase.table("companies").select("id", count="exact").execute()
            ct_res = self.supabase.table("contacts").select("id", count="exact").execute()
            j_res = self.supabase.table("job_postings").select("id", count="exact").execute()
            stats["companies"] = c_res.count if c_res.count is not None else len(c_res.data)
            stats["contacts"] = ct_res.count if ct_res.count is not None else len(ct_res.data)
            stats["jobs"] = j_res.count if j_res.count is not None else len(j_res.data)
        except Exception as e:
            logger.error("Failed to fetch Supabase entity stats: %s", e)
        return stats
