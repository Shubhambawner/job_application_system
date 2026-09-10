import json
import logging
from pathlib import Path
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
    Unified storage repository for the Job Search System.
    Operates with dual mode:
    1. Direct Supabase database sync if tables exist.
    2. Local resilient JSON cache in storage_data/ so scraping and state
       are 100% persisted even before remote schema migrations are applied.
    """

    def __init__(self, data_dir: Optional[Path] = None):
        self.data_dir = data_dir or (config.base_dir / "data_storage")
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.jobs_file = self.data_dir / "job_postings.json"
        self.companies_file = self.data_dir / "companies.json"
        self.contacts_file = self.data_dir / "contacts.json"
        self.agencies_file = self.data_dir / "agencies.json"
        self.state_file = self.data_dir / "source_states.json"

        # Initialize local storage files
        for f in [self.jobs_file, self.companies_file, self.contacts_file, self.agencies_file, self.state_file]:
            if not f.exists():
                f.write_text("{}", encoding="utf-8")

        self.supabase = None
        if config.supabase_url and config.supabase_key:
            try:
                from supabase import create_client
                self.supabase = create_client(config.supabase_url, config.supabase_key)
            except Exception as e:
                logger.warning("Supabase client init failed, continuing in local cache mode: %s", e)

    def _load_json(self, path: Path) -> Dict[str, Any]:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_json(self, path: Path, data: Dict[str, Any]) -> None:
        try:
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            logger.error("Failed to save to %s: %s", path, e)

    def save_job_summary(self, summary: ScrapedJobSummary, source: str = "linkedin") -> None:
        """Upserts Stage 1 index scraped job."""
        jobs = self._load_json(self.jobs_file)
        key = f"{source}:{summary.job_id}"
        existing = jobs.get(key, {})

        jobs[key] = {
            "source": source,
            "source_job_id": summary.job_id,
            "title": summary.title,
            "company_name": summary.company_name,
            "location": summary.location,
            "posted_time_raw": summary.posted_relative,
            "apply_type": "easy_apply" if summary.easy_apply else "external",
            "apply_url": f"https://www.linkedin.com/jobs/view/{summary.job_id}/",
            "status": existing.get("status", "INDEXED"),
            "logo_url": summary.logo_url,
            "first_seen_at": existing.get("first_seen_at", datetime.utcnow().isoformat()),
            "last_seen_at": datetime.utcnow().isoformat(),
            "raw_summary": summary.raw_data
        }
        self._save_json(self.jobs_file, jobs)

        # Cache company locally if available
        if summary.company_name and summary.company_name != "Unknown Company":
            companies = self._load_json(self.companies_file)
            c_key = summary.company_name.strip().lower()
            if c_key not in companies:
                companies[c_key] = {
                    "name": summary.company_name,
                    "url": None,
                    "domain": None,
                    "logo_url": summary.logo_url,
                    "updated_at": datetime.utcnow().isoformat()
                }
                self._save_json(self.companies_file, companies)

        # Sync to Supabase if table exists
        if self.supabase:
            try:
                comp_id = None
                if summary.company_name and summary.company_name != "Unknown Company":
                    c_res = self.supabase.table("companies").upsert({
                        "name": summary.company_name,
                        "logo_url": summary.logo_url
                    }, on_conflict="name").execute()
                    if c_res.data:
                        comp_id = c_res.data[0].get("id")
                    else:
                        fc = self.supabase.table("companies").select("id").eq("name", summary.company_name).limit(1).execute()
                        if fc.data:
                            comp_id = fc.data[0].get("id")

                payload = {
                    "source": source,
                    "source_job_id": summary.job_id,
                    "title": summary.title,
                    "company_id": comp_id,
                    "company_name": summary.company_name,
                    "location": summary.location,
                    "apply_type": "easy_apply" if summary.easy_apply else "external",
                    "apply_url": f"https://www.linkedin.com/jobs/view/{summary.job_id}/",
                    "posted_time_raw": summary.posted_relative,
                    "status": existing.get("status", "INDEXED")
                }
                self.supabase.table("job_postings").upsert(payload, on_conflict="source,source_job_id").execute()
            except Exception as e:
                logger.debug("Supabase summary sync error: %s", e)

    def save_job_detail(self, detail: ScrapedJobDetail) -> None:
        """Upserts Stage 2 enriched job details with companies, agencies, and contacts."""
        # 1. Company
        companies = self._load_json(self.companies_file)
        company_key = detail.company.name.strip().lower()
        companies[company_key] = {
            "name": detail.company.name,
            "url": detail.company.url,
            "domain": detail.company.domain,
            "logo_url": detail.company.logo_url,
            "updated_at": datetime.utcnow().isoformat()
        }
        self._save_json(self.companies_file, companies)

        # 2. Hiring Agency if detected
        if detail.agency:
            agencies = self._load_json(self.agencies_file)
            agency_key = detail.agency.name.strip().lower()
            agencies[agency_key] = {
                "name": detail.agency.name,
                "url": detail.agency.url,
                "domain": detail.agency.domain,
                "updated_at": datetime.utcnow().isoformat()
            }
            self._save_json(self.agencies_file, agencies)

        # 3. Contacts
        contacts = self._load_json(self.contacts_file)
        saved_contact_keys = []
        for contact in detail.contacts:
            c_key = contact.linkedin_url or f"{contact.name}@{detail.company.name}"
            contacts[c_key] = {
                "name": contact.name,
                "linkedin_url": contact.linkedin_url,
                "headline": contact.headline,
                "avatar_url": contact.avatar_url,
                "contact_type": contact.contact_type,
                "company_name": contact.company_name or detail.company.name,
                "agency_name": contact.agency_name,
                "role_in_job": contact.role_in_job,
                "tied_job_ids": list(set(contacts.get(c_key, {}).get("tied_job_ids", []) + [detail.job_id])),
                "updated_at": datetime.utcnow().isoformat()
            }
            saved_contact_keys.append(c_key)
        self._save_json(self.contacts_file, contacts)

        # 4. Job Posting
        jobs = self._load_json(self.jobs_file)
        key = f"{detail.source}:{detail.job_id}"
        existing = jobs.get(key, {})

        jobs[key] = {
            **existing,
            "source": detail.source,
            "source_job_id": detail.job_id,
            "title": detail.title,
            "company_name": detail.company.name,
            "agency_name": detail.agency.name if detail.agency else None,
            "location": detail.location,
            "workplace_type": detail.workplace_type,
            "employment_type": detail.employment_type,
            "posted_time_raw": detail.posted_time_raw or existing.get("posted_time_raw"),
            "applicant_count": detail.applicant_count,
            "apply_type": "easy_apply" if detail.easy_apply else "external",
            "apply_url": detail.apply_url or existing.get("apply_url"),
            "raw_apply_url": detail.raw_apply_url,
            "jrd_text": detail.jrd_text,
            "status": "ENRICHED",
            "contact_keys": saved_contact_keys,
            "similar_jobs": detail.similar_jobs,
            "metadata": detail.metadata,
            "enriched_at": datetime.utcnow().isoformat()
        }
        self._save_json(self.jobs_file, jobs)
        logger.info("Successfully enriched and saved job %s (%s at %s)", detail.job_id, detail.title, detail.company.name)

        # Real-time Supabase sync
        self._sync_detail_to_supabase(detail)

    def _sync_detail_to_supabase(self, detail: ScrapedJobDetail) -> None:
        """Syncs an enriched job and all relational entities to Supabase."""
        if not self.supabase:
            return
        try:
            # 1. Company
            comp_id = None
            if detail.company and detail.company.name:
                c_res = self.supabase.table("companies").upsert({
                    "name": detail.company.name,
                    "website_url": detail.company.url,
                    "domain": detail.company.domain,
                    "logo_url": detail.company.logo_url
                }, on_conflict="name").execute()
                if c_res.data:
                    comp_id = c_res.data[0].get("id")
                else:
                    fetch_c = self.supabase.table("companies").select("id").eq("name", detail.company.name).limit(1).execute()
                    if fetch_c.data:
                        comp_id = fetch_c.data[0].get("id")

            # 2. Hiring Agency
            agency_id = None
            if detail.agency and detail.agency.name:
                a_res = self.supabase.table("hiring_agencies").upsert({
                    "name": detail.agency.name,
                    "website_url": detail.agency.url,
                    "domain": detail.agency.domain
                }, on_conflict="name").execute()
                if a_res.data:
                    agency_id = a_res.data[0].get("id")

            # 3. Job Posting
            job_payload = {
                "source": detail.source,
                "source_job_id": detail.job_id,
                "title": detail.title,
                "company_id": comp_id,
                "company_name": detail.company.name,
                "agency_id": agency_id,
                "location": detail.location,
                "workplace_type": detail.workplace_type,
                "employment_type": detail.employment_type,
                "apply_type": "easy_apply" if detail.easy_apply else "external",
                "apply_url": detail.apply_url or f"https://www.linkedin.com/jobs/view/{detail.job_id}/",
                "raw_apply_url": detail.raw_apply_url,
                "posted_time_raw": detail.posted_time_raw,
                "applicant_count": detail.applicant_count,
                "jrd_text": detail.jrd_text,
                "status": "ENRICHED",
                "metadata": detail.metadata or {}
            }
            j_res = self.supabase.table("job_postings").upsert(job_payload, on_conflict="source,source_job_id").execute()
            job_db_id = j_res.data[0].get("id") if j_res.data else None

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
                    c_res = self.supabase.table("contacts").upsert(c_payload, on_conflict="linkedin_url").execute()
                else:
                    c_res = self.supabase.table("contacts").insert(c_payload).execute()

                contact_db_id = c_res.data[0].get("id") if c_res.data else None
                if job_db_id and contact_db_id:
                    self.supabase.table("job_recruiter_links").upsert({
                        "job_posting_id": job_db_id,
                        "contact_id": contact_db_id,
                        "role_in_job": contact.role_in_job or "hiring_team"
                    }, on_conflict="job_posting_id,contact_id").execute()
        except Exception as e:
            logger.debug("Supabase detail sync error: %s", e)

    def get_source_state(self, source_name: str) -> Dict[str, Any]:
        states = self._load_json(self.state_file)
        return states.get(source_name, {"cursor_offset": 0, "last_polled_at": None, "seen_job_ids": []})

    def update_source_state(self, source_name: str, state_update: Dict[str, Any]) -> None:
        states = self._load_json(self.state_file)
        current = states.get(source_name, {})
        current.update(state_update)
        current["updated_at"] = datetime.utcnow().isoformat()
        states[source_name] = current
        self._save_json(self.state_file, states)

    def has_job(self, source: str, job_id: str) -> bool:
        """Returns True if the job has already been indexed."""
        jobs = self._load_json(self.jobs_file)
        return f"{source}:{job_id}" in jobs

    def list_unprocessed_jobs(self, limit: int = 25) -> List[Dict[str, Any]]:
        """Returns jobs that have status INDEXED and need enrichment."""
        jobs = self._load_json(self.jobs_file)
        return [j for j in jobs.values() if j.get("status") == "INDEXED"][:limit]


    def get_search_configs(self) -> List[Dict[str, Any]]:
        """Load registered search filter polling configs."""
        configs_file = self.data_dir / "search_configs.json"
        if not configs_file.exists():
            return []
        data = self._load_json(configs_file)
        return data.get("configs", [])

    def save_search_configs(self, configs: List[Dict[str, Any]]) -> None:
        """Save registered search filter polling configs."""
        configs_file = self.data_dir / "search_configs.json"
        self._save_json(configs_file, {"configs": configs, "updated_at": datetime.utcnow().isoformat()})

    def update_search_config_poll_time(self, config_id: str, jobs_scraped_count: int = 0) -> None:
        """Updates last_polled_at timestamp for a specific search config."""
        configs = self.get_search_configs()
        for cfg in configs:
            if cfg.get("id") == config_id:
                cfg["last_polled_at"] = datetime.utcnow().isoformat()
                cfg["total_jobs_scraped"] = cfg.get("total_jobs_scraped", 0) + jobs_scraped_count
                break
        self.save_search_configs(configs)

    def sync_all_to_supabase(self) -> Dict[str, int]:
        """Syncs all locally cached jobs, companies, and contacts to Supabase."""
        stats = {"companies": 0, "contacts": 0, "jobs": 0}
        if not self.supabase:
            logger.warning("Supabase client not initialized; cannot sync.")
            return stats

        # 1. Sync Companies (from companies.json AND job_postings.json)
        companies = self._load_json(self.companies_file)
        jobs = self._load_json(self.jobs_file)
        for j in jobs.values():
            c_name = j.get("company_name")
            if c_name and c_name != "Unknown Company":
                c_key = c_name.strip().lower()
                if c_key not in companies:
                    companies[c_key] = {
                        "name": c_name,
                        "url": None,
                        "domain": None,
                        "logo_url": j.get("logo_url"),
                        "updated_at": datetime.utcnow().isoformat()
                    }
        self._save_json(self.companies_file, companies)

        company_id_map = {}
        for c in companies.values():
            try:
                res = self.supabase.table("companies").upsert({
                    "name": c.get("name"),
                    "website_url": c.get("url"),
                    "domain": c.get("domain"),
                    "logo_url": c.get("logo_url")
                }, on_conflict="name").execute()
                if res.data:
                    company_id_map[c.get("name")] = res.data[0].get("id")
                else:
                    fc = self.supabase.table("companies").select("id").eq("name", c.get("name")).limit(1).execute()
                    if fc.data:
                        company_id_map[c.get("name")] = fc.data[0].get("id")
                stats["companies"] += 1
            except Exception as e:
                logger.debug("Supabase company sync error: %s", e)

        # 2. Sync Contacts
        contacts = self._load_json(self.contacts_file)
        contact_id_map = {}
        for c in contacts.values():
            try:
                c_name = c.get("company_name")
                cid = company_id_map.get(c_name)
                payload = {
                    "name": c.get("name"),
                    "headline": c.get("headline"),
                    "avatar_url": c.get("avatar_url"),
                    "contact_type": c.get("contact_type", "in_house_hr"),
                    "company_id": cid
                }
                if c.get("linkedin_url"):
                    payload["linkedin_url"] = c.get("linkedin_url")
                    res = self.supabase.table("contacts").upsert(payload, on_conflict="linkedin_url").execute()
                else:
                    res = self.supabase.table("contacts").insert(payload).execute()
                if res.data:
                    contact_id_map[c.get("linkedin_url") or c.get("name")] = res.data[0].get("id")
                stats["contacts"] += 1
            except Exception as e:
                logger.debug("Supabase contact sync error: %s", e)

        # 3. Sync Jobs
        for j in jobs.values():
            try:
                c_name = j.get("company_name")
                cid = company_id_map.get(c_name)
                res = self.supabase.table("job_postings").upsert({
                    "source": j.get("source", "linkedin"),
                    "source_job_id": j.get("source_job_id"),
                    "title": j.get("title"),
                    "company_id": cid,
                    "company_name": c_name,
                    "location": j.get("location"),
                    "workplace_type": j.get("workplace_type"),
                    "employment_type": j.get("employment_type"),
                    "apply_type": j.get("apply_type", "external"),
                    "apply_url": j.get("apply_url"),
                    "raw_apply_url": j.get("raw_apply_url"),
                    "posted_time_raw": j.get("posted_time_raw"),
                    "applicant_count": j.get("applicant_count"),
                    "jrd_text": j.get("jrd_text"),
                    "status": j.get("status", "INDEXED"),
                    "metadata": j.get("metadata", {})
                }, on_conflict="source,source_job_id").execute()
                stats["jobs"] += 1
            except Exception as e:
                logger.debug("Supabase job sync error: %s", e)

        logger.info("Supabase sync completed: %s", stats)
        return stats

