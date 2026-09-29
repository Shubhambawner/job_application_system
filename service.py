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

    def _enrich_job_stages_and_artifacts(self, jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Enriches job postings with linked tailored resumes, cold outreach drafts,
        CDP application tasks, queue states, unified stages telemetry, and eligibility flags.
        """
        if not jobs or not self.supabase:
            return jobs

        job_ids = [j["id"] for j in jobs if j.get("id")]
        apply_urls = [j.get("apply_url") for j in jobs if j.get("apply_url")]

        # 1. Fetch linked tailored resumes
        resumes_by_job: Dict[str, Dict[str, Any]] = {}
        if job_ids:
            try:
                res_r = self.supabase.table("tailored_resumes").select("*").in_("job_posting_id", job_ids).execute()
                for r in (res_r.data or []):
                    resumes_by_job[r.get("job_posting_id")] = r
            except Exception as e:
                logger.debug("Error querying tailored_resumes for jobs: %s", e)

        # 2. Fetch linked cold email drafts
        drafts_by_job: Dict[str, Dict[str, Any]] = {}
        if job_ids:
            try:
                res_d = self.supabase.table("cold_email_drafts").select("*").in_("job_posting_id", job_ids).execute()
                for d in (res_d.data or []):
                    drafts_by_job[d.get("job_posting_id")] = d
            except Exception as e:
                logger.debug("Error querying cold_email_drafts for jobs: %s", e)

        # 3. Fetch linked application tasks & queue items (matching apply_url or source_job_id)
        all_lookup_urls = set()
        for j in jobs:
            if j.get("apply_url"):
                all_lookup_urls.add(j["apply_url"])
            if j.get("source_job_id"):
                all_lookup_urls.add(f"https://www.linkedin.com/jobs/view/{j['source_job_id']}/")

        tasks_by_url: Dict[str, Dict[str, Any]] = {}
        queue_by_url: Dict[str, Dict[str, Any]] = {}
        if all_lookup_urls:
            try:
                res_t = self.supabase.table("tasks").select("*, task_artifacts(*)").in_("job_url", list(all_lookup_urls)).execute()
                for t in (res_t.data or []):
                    tasks_by_url[t.get("job_url")] = t
            except Exception as e:
                logger.debug("Error querying tasks for jobs: %s", e)

            try:
                res_q = self.supabase.table("task_queue").select("*").in_("job_url", list(all_lookup_urls)).execute()
                for q in (res_q.data or []):
                    queue_by_url[q.get("job_url")] = q
            except Exception as e:
                logger.debug("Error querying task_queue for jobs: %s", e)

        # 4. Compute unified stage status, active process, and eligibility for each job
        for j in jobs:
            jid = j.get("id")
            apply_url = j.get("apply_url")
            job_link = f"https://www.linkedin.com/jobs/view/{j.get('source_job_id')}/" if j.get("source_job_id") else None

            t_resume = resumes_by_job.get(jid)
            c_draft = drafts_by_job.get(jid)
            task = tasks_by_url.get(apply_url) or (tasks_by_url.get(job_link) if job_link else None)
            q_item = queue_by_url.get(apply_url) or (queue_by_url.get(job_link) if job_link else None)

            # Stage 1: JD Scrape
            jrd = j.get("jrd_text") or ""
            has_jd = len(jrd.strip()) > 50
            stage_scrape = {
                "status": "SCRAPED" if has_jd else "PENDING",
                "char_count": len(jrd),
                "word_count": len(jrd.split()) if has_jd else 0
            }

            # Stage 2: Filter Agent
            dec = j.get("decision")
            stage_filter = {
                "status": dec if dec in ["YES", "NO"] else "PENDING",
                "tier": j.get("matched_tier"),
                "reason": j.get("decision_reason") or j.get("decision_explanation"),
                "yoe": j.get("extracted_yoe")
            }

            # Stage 3: Recruiter & Email Enrichment
            recruiter_links = j.get("job_recruiter_links") or []
            recruiter_count = len(recruiter_links)
            emails_count = sum(1 for l in recruiter_links if (l.get("contacts") or {}).get("email"))
            enrich_meta = (j.get("metadata") or {}).get("enrichment") or {}
            enrich_status = enrich_meta.get("status")
            if not enrich_status:
                if j.get("is_enriched") or emails_count > 0:
                    enrich_status = "DONE"
                elif recruiter_count > 0:
                    enrich_status = "PARTIAL"
                else:
                    enrich_status = "PENDING"
            stage_enrich = {
                "status": enrich_status,
                "recruiter_count": recruiter_count,
                "emails_count": emails_count,
                "reason": enrich_meta.get("reason")
            }

            # Stage 4: Resume Tailoring
            has_tailored = bool(j.get("resume_tailored") or t_resume)
            stage_resume = {
                "status": "TAILORED" if has_tailored else "PENDING",
                "subtype": j.get("resume_subtype") or (t_resume.get("template_name") if t_resume else None),
                "pdf_url": t_resume.get("pdf_url") or t_resume.get("local_path") if t_resume else None
            }

            # Stage 5: Cold Outreach
            has_draft = bool(j.get("cold_mail_drafted") or c_draft)
            if has_draft:
                outreach_status = "DRAFTED"
            elif enrich_status == "NOT_EXPOSED":
                outreach_status = "SKIPPED"
            else:
                outreach_status = "PENDING"
            stage_outreach = {
                "status": outreach_status,
                "recipient_email": c_draft.get("recipient_email") if c_draft else None,
                "recipient_name": c_draft.get("recipient_name") if c_draft else None,
                "subject": c_draft.get("subject") if c_draft else None,
                "draft_id": c_draft.get("appscript_draft_id") or c_draft.get("id") if c_draft else None
            }

            # Stage 6: Application Execution
            task_status = None
            if task:
                task_status = task.get("status")
            elif q_item:
                task_status = q_item.get("status", "QUEUED")
            stage_application = {
                "status": task_status or "PENDING",
                "task_id": task.get("id") if task else (q_item.get("task_id") if q_item else None),
                "engine": task.get("engine") if task else None,
                "duration": task.get("duration_seconds") if task else None,
                "cost": task.get("cost_usd") if task else None
            }

            # Check if application task is actively running or queued
            is_active_queue = bool(q_item and q_item.get("status") in ["QUEUED", "PROCESSING"])
            is_active_task = bool(task and task.get("status") in ["RUNNING", "PROCESSING"])
            is_in_flight = is_active_queue or is_active_task

            # Unified 4-State Pipeline Lifecycle (PROCESSING, PAUSED, ERRORED, COMPLETE)
            raw_status = (j.get("status") or "").upper()
            if is_in_flight:
                pipeline_status = "PROCESSING"
            elif str(stage_application.get("status")) in ["FAILED", "ERROR"] and raw_status not in ["PROCESSING", "COMPLETE"]:
                pipeline_status = "ERRORED"
            elif raw_status in ["PROCESSING", "PAUSED", "ERRORED", "COMPLETE"]:
                pipeline_status = raw_status
            elif dec == "NO" or str(stage_application["status"]) in ["SUBMITTED", "READY_FOR_REVIEW", "COMPLETED"]:
                pipeline_status = "COMPLETE"
            else:
                pipeline_status = "PAUSED"

            j["status"] = pipeline_status
            j["pipeline_status"] = pipeline_status

            active_node = (j.get("metadata") or {}).get("current_node")
            if not active_node:
                if not has_jd: active_node = "scrape"
                elif not dec: active_node = "filter"
                elif enrich_status == "PENDING": active_node = "enrichment"
                elif not has_tailored: active_node = "resume"
                elif not has_draft and emails_count > 0: active_node = "cold_mail"
                elif stage_application["status"] != "PENDING": active_node = "application"
                else: active_node = "application"

            curr_proc_label = f"{pipeline_status} ({active_node.capitalize()})" if pipeline_status == "PROCESSING" else pipeline_status

            # Strict Eligibility Flags (No retry if queued or processing; only eligible when errored)
            is_errored_state = pipeline_status == "ERRORED" or str(stage_application.get("status")) in ["FAILED", "ERROR"]
            is_processing_state = pipeline_status == "PROCESSING" or is_in_flight

            eligibility = {
                "can_pause": is_processing_state,
                "can_resume": pipeline_status in ["PAUSED", "ERRORED"] and not is_in_flight,
                "can_retry": is_errored_state and not is_in_flight,
                "can_scrape": not is_in_flight,
                "can_filter": has_jd and not is_in_flight,
                "can_enrich": dec == "YES" and not is_in_flight,
                "can_tailor": dec == "YES" and not is_in_flight,
                "can_cold_mail": dec == "YES" and (emails_count > 0 or recruiter_count > 0) and not is_in_flight,
                "can_apply": (dec == "YES" and bool(apply_url) and is_errored_state and not is_in_flight),
                "can_cascade": dec != "NO" and not is_in_flight
            }

            # Attach to job dictionary
            comp_name = (j.get("companies") or {}).get("name") or j.get("company_name") or "Unknown Company"
            j["company"] = comp_name
            j["tailored_resume"] = t_resume
            j["cold_email_draft"] = c_draft
            j["application_task"] = task
            j["task_queue_item"] = q_item
            j["stages"] = {
                "scrape": stage_scrape,
                "filter": stage_filter,
                "enrichment": stage_enrich,
                "resume": stage_resume,
                "cold_mail": stage_outreach,
                "application": stage_application
            }
            j["current_process"] = {
                "code": pipeline_status,
                "label": curr_proc_label
            }
            j["eligibility"] = eligibility

        return jobs

    def get_jobs(self, limit: int = 100, decision: Optional[str] = None) -> List[Dict[str, Any]]:
        """Fetches jobs list with linked companies, hiring agencies, recruiter contacts, and enriched stage telemetry."""
        if not self.supabase:
            return []
        query = self.supabase.table("job_postings").select(
            "*, companies(*), hiring_agencies(*), job_recruiter_links(*, contacts(*))"
        ).order("created_at", desc=True).limit(limit)
        if decision:
            query = query.eq("decision", decision)
        res = query.execute()
        jobs = res.data or []
        return self._enrich_job_stages_and_artifacts(jobs)

    def get_job_by_id(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Fetches single job with full JD, company info, hiring agency, recruiter links, and stage telemetry."""
        if not self.supabase:
            return None
        query = self.supabase.table("job_postings").select(
            "*, companies(*), hiring_agencies(*), job_recruiter_links(*, contacts(*))"
        ).limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()
        if not res.data:
            return None
        enriched_list = self._enrich_job_stages_and_artifacts(res.data)
        return enriched_list[0] if enriched_list else None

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

    def get_job_stage_telemetry(self, job_id: str) -> Optional[Dict[str, Any]]:
        """
        Gathers comprehensive stage-by-stage multi-run telemetry and artifacts
        for a specific job posting.
        """
        if not self.supabase:
            return None

        # 1. Fetch base job posting with relations
        query = self.supabase.table("job_postings").select(
            "*, companies(*), hiring_agencies(*), job_recruiter_links(*, contacts(*))"
        ).limit(1)
        if "-" in job_id and len(job_id) > 20:
            res = query.eq("id", job_id).execute()
        else:
            res = query.eq("source_job_id", job_id).execute()

        if not res.data:
            return None

        job = self._enrich_job_stages_and_artifacts(res.data)[0]
        actual_id = job["id"]

        # Collect lookup URLs
        lookup_urls = set()
        if job.get("apply_url"):
            lookup_urls.add(job["apply_url"])
        if job.get("source_job_id"):
            lookup_urls.add(f"https://www.linkedin.com/jobs/view/{job['source_job_id']}/")
        url_list = list(lookup_urls)

        # 2. Stage 1: Scrape Telemetry — read persisted run history
        jrd = job.get("jrd_text") or ""
        meta = job.get("metadata") or {}
        raw_scrape_history = meta.get("scrape_history") or []
        scrape_runs = []
        for entry in raw_scrape_history:
            rn = entry.get("run_number", len(scrape_runs) + 1)
            status = entry.get("status", "SCRAPED")
            scrape_runs.append({
                "run_number": rn,
                "timestamp": entry.get("timestamp") or job.get("created_at"),
                "status": status,
                "summary": entry.get("error_message") if status == "FAILED" else None,
                "metrics": {
                    "char_count": entry.get("char_count", 0),
                    "word_count": entry.get("word_count", 0),
                    "source": entry.get("source", job.get("source", "linkedin"))
                },
                "data": {
                    "jrd_text": jrd if status == "SCRAPED" else None,
                    "jrd_html": job.get("jrd_html") if status == "SCRAPED" else None,
                    "source_job_id": job.get("source_job_id"),
                    "location": entry.get("location") or job.get("location"),
                    "employment_type": entry.get("employment_type") or job.get("employment_type"),
                    "seniority": entry.get("seniority"),
                    "error_message": entry.get("error_message")
                },
                "artifacts": []
            })

        # Fallback: synthesise a single run from job columns (pre-history jobs)
        if not scrape_runs:
            scrape_runs.append({
                "run_number": 1,
                "timestamp": job.get("created_at"),
                "status": "SCRAPED" if len(jrd.strip()) > 50 else "PENDING",
                "metrics": {
                    "char_count": len(jrd),
                    "word_count": len(jrd.split()) if jrd else 0,
                    "source": job.get("source", "linkedin")
                },
                "data": {
                    "jrd_text": jrd,
                    "jrd_html": job.get("jrd_html"),
                    "source_job_id": job.get("source_job_id"),
                    "location": job.get("location"),
                    "employment_type": job.get("employment_type"),
                    "seniority": job.get("seniority")
                },
                "artifacts": []
            })
        elif len(jrd.strip()) > 50 and not any(r.get("status") == "SCRAPED" for r in scrape_runs):
            # If job already had a JD but history only recorded subsequent errors, keep original scrape as Run 1
            scrape_runs.insert(0, {
                "run_number": 1,
                "timestamp": job.get("created_at"),
                "status": "SCRAPED",
                "metrics": {
                    "char_count": len(jrd),
                    "word_count": len(jrd.split()) if jrd else 0,
                    "source": job.get("source", "linkedin")
                },
                "data": {
                    "jrd_text": jrd,
                    "jrd_html": job.get("jrd_html"),
                    "source_job_id": job.get("source_job_id"),
                    "location": job.get("location"),
                    "employment_type": job.get("employment_type"),
                    "seniority": job.get("seniority")
                },
                "artifacts": []
            })
            for i, r in enumerate(scrape_runs):
                r["run_number"] = i + 1

        # Always surface the most recent scrape error as a visible run if it's newer than history
        last_err = job.get("last_scrape_error")
        last_err_at = job.get("last_scrape_error_at")
        if last_err and last_err_at:
            already_in_history = any(
                r.get("data", {}).get("error_message") == last_err
                for r in scrape_runs
                if r.get("status") == "FAILED"
            )
            if not already_in_history:
                scrape_runs.append({
                    "run_number": len(scrape_runs) + 1,
                    "timestamp": last_err_at,
                    "status": "FAILED",
                    "summary": last_err,
                    "metrics": {"char_count": 0, "word_count": 0, "source": job.get("source", "linkedin")},
                    "data": {"error_message": last_err, "source_job_id": job.get("source_job_id")},
                    "artifacts": []
                })


        # 3. Stage 2: Filter Telemetry
        dec = job.get("decision")
        meta = job.get("metadata") or {}
        filter_history = meta.get("filter_history") or []
        filter_runs = []
        if filter_history:
            for idx, fh in enumerate(filter_history, start=1):
                filter_runs.append({
                    "run_number": idx,
                    "timestamp": fh.get("timestamp") or job.get("updated_at"),
                    "status": fh.get("decision", dec or "PENDING"),
                    "tier": fh.get("tier") or job.get("matched_tier"),
                    "metrics": {
                        "extracted_yoe": fh.get("yoe") or job.get("extracted_yoe"),
                        "match_score": fh.get("score")
                    },
                    "data": {
                        "decision": fh.get("decision") or dec,
                        "reason": fh.get("reason") or job.get("decision_reason"),
                        "explanation": fh.get("explanation") or job.get("decision_explanation")
                    },
                    "artifacts": []
                })
        else:
            filter_runs.append({
                "run_number": 1,
                "timestamp": job.get("updated_at") or job.get("created_at"),
                "status": dec if dec in ["YES", "NO"] else "PENDING",
                "tier": job.get("matched_tier"),
                "metrics": {
                    "extracted_yoe": job.get("extracted_yoe"),
                    "tier": job.get("matched_tier")
                },
                "data": {
                    "decision": dec or "PENDING",
                    "reason": job.get("decision_reason"),
                    "explanation": job.get("decision_explanation"),
                    "matched_tier": job.get("matched_tier")
                },
                "artifacts": []
            })

        # 4. Stage 3: Enrichment Telemetry
        recruiter_links = job.get("job_recruiter_links") or []
        contacts_data = []
        for l in recruiter_links:
            c = l.get("contacts") or {}
            contacts_data.append({
                "id": c.get("id"),
                "name": c.get("name"),
                "first_name": c.get("first_name"),
                "last_name": c.get("last_name"),
                "title": c.get("title"),
                "email": c.get("email"),
                "email_source": c.get("email_source"),
                "is_email_verified": c.get("is_email_verified"),
                "linkedin_url": c.get("linkedin_url"),
                "headline": c.get("headline")
            })

        enrich_meta = meta.get("enrichment") or {}
        enrich_status = enrich_meta.get("status")
        if not enrich_status:
            emails_count = sum(1 for c in contacts_data if c.get("email"))
            if job.get("is_enriched") or emails_count > 0:
                enrich_status = "DONE"
            elif contacts_data:
                enrich_status = "PARTIAL"
            else:
                enrich_status = "PENDING"

        raw_enrich_history = meta.get("enrichment_history") or []
        enrich_runs = []
        for entry in raw_enrich_history:
            rn = entry.get("run_number", len(enrich_runs) + 1)
            run_status = entry.get("status", enrich_status)
            # Attach live contacts only to the latest DONE/PARTIAL run; earlier runs carry summary only
            is_latest = rn == len(raw_enrich_history)
            enrich_runs.append({
                "run_number": rn,
                "timestamp": entry.get("timestamp") or job.get("updated_at"),
                "status": run_status,
                "summary": entry.get("reason") if run_status in ("SCOUT_ERROR", "NOT_EXPOSED", "UNKNOWN_COMPANY") else None,
                "metrics": {
                    "recruiter_count": len(contacts_data) if is_latest else entry.get("contacts_count", 0),
                    "emails_count": sum(1 for c in contacts_data if c.get("email")) if is_latest else entry.get("emails_found", 0),
                    "company_domain": enrich_meta.get("domain") or (job.get("companies") or {}).get("domain")
                },
                "data": {
                    "recruiters": contacts_data if is_latest else [],
                    "domain": enrich_meta.get("domain") or (job.get("companies") or {}).get("domain"),
                    "reason": entry.get("reason"),
                    "hunter_queries": enrich_meta.get("hunter_queries") if is_latest else None
                },
                "artifacts": []
            })

        # Fallback: synthesize a single run for legacy jobs without history
        if not enrich_runs:
            enrich_runs.append({
                "run_number": 1,
                "timestamp": enrich_meta.get("timestamp") or job.get("updated_at"),
                "status": enrich_status,
                "metrics": {
                    "recruiter_count": len(contacts_data),
                    "emails_count": sum(1 for c in contacts_data if c.get("email")),
                    "company_domain": enrich_meta.get("domain") or (job.get("companies") or {}).get("domain")
                },
                "data": {
                    "recruiters": contacts_data,
                    "domain": enrich_meta.get("domain") or (job.get("companies") or {}).get("domain"),
                    "reason": enrich_meta.get("reason"),
                    "hunter_queries": enrich_meta.get("hunter_queries")
                },
                "artifacts": []
            })
        elif (contacts_data or job.get("is_enriched")) and not any(r.get("status") in ("DONE", "PARTIAL") for r in enrich_runs):
            enrich_runs.insert(0, {
                "run_number": 1,
                "timestamp": enrich_meta.get("timestamp") or job.get("created_at"),
                "status": "DONE" if (job.get("is_enriched") or any(c.get("email") for c in contacts_data)) else "PARTIAL",
                "metrics": {
                    "recruiter_count": len(contacts_data),
                    "emails_count": sum(1 for c in contacts_data if c.get("email")),
                    "company_domain": enrich_meta.get("domain") or (job.get("companies") or {}).get("domain")
                },
                "data": {
                    "recruiters": contacts_data,
                    "domain": enrich_meta.get("domain") or (job.get("companies") or {}).get("domain"),
                    "reason": enrich_meta.get("reason"),
                    "hunter_queries": enrich_meta.get("hunter_queries")
                },
                "artifacts": []
            })
            for i, r in enumerate(enrich_runs):
                r["run_number"] = i + 1

        # 5. Stage 4: Resume Tailoring Telemetry (Multi-Run support from tailored_resumes table)
        resume_runs = []
        try:
            res_r = self.supabase.table("tailored_resumes").select("*").eq("job_posting_id", actual_id).order("created_at", desc=False).execute()
            raw_resumes = res_r.data or []
            for idx, r in enumerate(raw_resumes, start=1):
                artifacts = []
                gdoc_url = r.get("google_docs_url") or r.get("resume_drive_url")
                pdf_url = r.get("pdf_url")
                if gdoc_url:
                    artifacts.append({
                        "name": "Google Docs Master Resume",
                        "type": "gdoc",
                        "url": gdoc_url
                    })
                    # Add direct export PDF link
                    doc_id = None
                    if "/document/d/" in gdoc_url:
                        try:
                            doc_id = gdoc_url.split("/document/d/")[1].split("/")[0]
                        except Exception:
                            pass
                    if doc_id:
                        artifacts.append({
                            "name": "Direct PDF Download",
                            "type": "pdf",
                            "url": f"https://docs.google.com/document/d/{doc_id}/export?format=pdf"
                        })
                elif pdf_url:
                    artifacts.append({
                        "name": "Tailored PDF Resume",
                        "type": "pdf",
                        "url": pdf_url
                    })

                row_status = (r.get("status") or "success").lower()
                is_failed = row_status == "failed"
                resume_runs.append({
                    "run_number": idx,
                    "id": r.get("id"),
                    "timestamp": r.get("created_at"),
                    "status": "FAILED" if is_failed else "TAILORED",
                    "summary": r.get("error_message") if is_failed else None,
                    "template_name": r.get("template_name") or r.get("resume_subtype"),
                    "metrics": {
                        "template": r.get("template_name") or "Standard ATS",
                        "version": f"v{idx}"
                    },
                    "data": {
                        "template_name": r.get("template_name"),
                        "google_docs_url": gdoc_url,
                        "pdf_url": pdf_url,
                        "resume_drive_url": r.get("resume_drive_url")
                    },
                    "artifacts": artifacts
                })
        except Exception as e:
            logger.debug("Error fetching tailored_resumes runs: %s", e)

        if not resume_runs and job.get("resume_tailored"):
            resume_runs.append({
                "run_number": 1,
                "timestamp": job.get("updated_at"),
                "status": "TAILORED",
                "template_name": job.get("resume_subtype") or "Tailored Resume",
                "metrics": { "template": job.get("resume_subtype") or "Tailored Resume" },
                "data": {},
                "artifacts": []
            })

        # 6. Stage 5: Cold Outreach Telemetry (Multi-Run support from cold_email_drafts table)
        outreach_runs = []
        try:
            res_d = self.supabase.table("cold_email_drafts").select("*").eq("job_posting_id", actual_id).order("created_at", desc=False).execute()
            raw_drafts = res_d.data or []
            for idx, d in enumerate(raw_drafts, start=1):
                artifacts = []
                if d.get("appscript_draft_id"):
                    artifacts.append({
                        "name": "Gmail Draft",
                        "type": "email_draft",
                        "draft_id": d.get("appscript_draft_id")
                    })
                outreach_runs.append({
                    "run_number": idx,
                    "id": d.get("id"),
                    "timestamp": d.get("created_at"),
                    "status": d.get("status") or "DRAFTED",
                    "summary": d.get("error_message"),
                    "metrics": {
                        "recipient": d.get("recipient_name"),
                        "email": d.get("recipient_email"),
                        "subject": d.get("subject")
                    },
                    "data": {
                        "recipient_name": d.get("recipient_name"),
                        "recipient_email": d.get("recipient_email"),
                        "subject": d.get("subject"),
                        "body_html": d.get("body_html"),
                        "body_text": d.get("body_text"),
                        "appscript_draft_id": d.get("appscript_draft_id")
                    },
                    "artifacts": artifacts
                })
        except Exception as e:
            logger.debug("Error fetching cold_email_drafts runs: %s", e)

        if not outreach_runs and job.get("cold_mail_drafted"):
            outreach_runs.append({
                "run_number": 1,
                "timestamp": job.get("updated_at"),
                "status": "DRAFTED",
                "metrics": {},
                "data": {},
                "artifacts": []
            })

        # 7. Stage 6: CDP Browser Application Telemetry (Multi-Run from tasks and task_queue)
        application_runs = []
        seen_task_ids = set()
        if url_list:
            try:
                tasks_res = self.supabase.table("tasks").select("*, task_artifacts(*)").in_("job_url", url_list).order("created_at", desc=False).execute()
                for idx, t in enumerate(tasks_res.data or [], start=1):
                    seen_task_ids.add(t.get("id"))
                    artifacts = []
                    review_screenshot = None
                    for a in (t.get("task_artifacts") or []):
                        art_url = a.get("s3_url") or a.get("file_url")
                        art_name = a.get("file_name") or "artifact"
                        art_type = a.get("file_type") or "file"
                        if "screenshot" in art_name.lower() or art_name.endswith((".png", ".jpg", ".jpeg")):
                            art_type = "image"
                            review_screenshot = art_url
                        elif art_name.endswith(".log"):
                            art_type = "log"
                        elif art_name.endswith(".jsonl"):
                            art_type = "jsonl"
                        elif art_name.endswith(".pdf"):
                            art_type = "pdf"
                        artifacts.append({
                            "name": art_name,
                            "type": art_type,
                            "url": art_url
                        })

                    application_runs.append({
                        "run_number": idx,
                        "task_id": t.get("id"),
                        "timestamp": t.get("created_at"),
                        "updated_at": t.get("updated_at"),
                        "status": t.get("status"),
                        "mode": t.get("mode", "dev"),
                        "portal_family": t.get("portal_family"),
                        "duration_seconds": t.get("duration_seconds"),
                        "model": t.get("model"),
                        "engine": t.get("engine"),
                        "tokens": {
                            "input": t.get("input_tokens"),
                            "output": t.get("output_tokens"),
                            "total": t.get("total_tokens")
                        },
                        "cost_usd": t.get("cost_usd"),
                        "summary": t.get("summary"),
                        "review_screenshot": review_screenshot,
                        "profile_snapshot": t.get("profile_snapshot"),
                        "artifacts": artifacts
                    })
            except Exception as e:
                logger.debug("Error fetching tasks runs: %s", e)

            # Check task_queue for queued or failed items not represented in tasks
            try:
                queue_res = self.supabase.table("task_queue").select("*").in_("job_url", url_list).order("created_at", desc=False).execute()
                for q in (queue_res.data or []):
                    qid = q.get("task_id")
                    if qid not in seen_task_ids:
                        run_num = len(application_runs) + 1
                        application_runs.append({
                            "run_number": run_num,
                            "task_id": qid,
                            "timestamp": q.get("created_at"),
                            "status": q.get("status"),
                            "mode": q.get("mode", "dev"),
                            "summary": f"Task state in queue: {q.get('status')} (Attempts: {q.get('attempts', 0)}/{q.get('max_attempts', 3)})",
                            "artifacts": []
                        })
            except Exception as e:
                logger.debug("Error fetching task_queue runs: %s", e)

        return {
            "job": job,
            "stages": {
                "scrape": {
                    "name": "Job Description Scrape",
                    "stage_key": "scrape",
                    "status": job.get("stages", {}).get("scrape", {}).get("status", "PENDING"),
                    "runs": scrape_runs
                },
                "filter": {
                    "name": "AI Fit Filter",
                    "stage_key": "filter",
                    "status": job.get("stages", {}).get("filter", {}).get("status", "PENDING"),
                    "runs": filter_runs
                },
                "enrichment": {
                    "name": "Recruiter & Email Enrichment",
                    "stage_key": "enrichment",
                    "status": job.get("stages", {}).get("enrichment", {}).get("status", "PENDING"),
                    "runs": enrich_runs
                },
                "resume": {
                    "name": "Resume Tailor Engine",
                    "stage_key": "resume",
                    "status": job.get("stages", {}).get("resume", {}).get("status", "PENDING"),
                    "runs": resume_runs
                },
                "cold_mail": {
                    "name": "Cold Outreach Mail",
                    "stage_key": "cold_mail",
                    "status": job.get("stages", {}).get("cold_mail", {}).get("status", "PENDING"),
                    "runs": outreach_runs
                },
                "application": {
                    "name": "CDP Browser Application",
                    "stage_key": "application",
                    "status": job.get("stages", {}).get("application", {}).get("status", "PENDING"),
                    "runs": application_runs
                }
            }
        }

    def get_job_raw_db(self, job_id: str) -> Dict[str, Any]:
        """Fetches raw, untouched JSON records from Supabase tables and Redis queue stats for complete debugging transparency."""
        if not self.supabase:
            return {"error": "Supabase client unavailable"}

        actual_id = job_id
        if "-" not in job_id or len(job_id) <= 20:
            res = self.supabase.table("job_postings").select("id").eq("source_job_id", job_id).limit(1).execute()
            if res.data:
                actual_id = res.data[0]["id"]

        jp_res = self.supabase.table("job_postings").select("*, companies(*), hiring_agencies(*)").eq("id", actual_id).limit(1).execute()
        job_data = jp_res.data[0] if jp_res.data else {}

        apply_url = job_data.get("apply_url")
        s_id = job_data.get("source_job_id")
        url_list = [u for u in [apply_url, f"https://www.linkedin.com/jobs/view/{s_id}/" if s_id else None] if u]

        tasks = []
        if url_list:
            try:
                t_res = self.supabase.table("tasks").select("*, task_artifacts(*)").in_("job_url", url_list).order("created_at", desc=True).execute()
                tasks = t_res.data or []
            except Exception as e:
                logger.debug("Error fetching raw tasks: %s", e)

        queue = []
        if url_list:
            try:
                q_res = self.supabase.table("task_queue").select("*").in_("job_url", url_list).order("created_at", desc=True).execute()
                queue = q_res.data or []
            except Exception as e:
                logger.debug("Error fetching raw task_queue: %s", e)

        resumes = []
        try:
            r_res = self.supabase.table("tailored_resumes").select("*").eq("job_posting_id", actual_id).order("created_at", desc=True).execute()
            resumes = r_res.data or []
        except Exception as e:
            logger.debug("Error fetching raw tailored_resumes: %s", e)

        drafts = []
        try:
            d_res = self.supabase.table("cold_email_drafts").select("*").eq("job_posting_id", actual_id).order("created_at", desc=True).execute()
            drafts = d_res.data or []
        except Exception as e:
            logger.debug("Error fetching raw cold_email_drafts: %s", e)

        redis_stats = {}
        try:
            from shared.redis_event_bus import event_bus
            redis_stats = event_bus.get_queue_stats()
        except Exception as e:
            redis_stats = {"error": str(e)}

        return {
            "job_id": actual_id,
            "job_postings": job_data,
            "tasks": tasks,
            "task_queue": queue,
            "tailored_resumes": resumes,
            "cold_email_drafts": drafts,
            "redis_state": redis_stats
        }

