"""
Pipeline Event Orchestrator for Job Application System.
Listens to Redis Streams and coordinates the end-to-end agent cascade:
Scraped -> Filter -> Approved -> Enrichment -> Fan-out (Resume Tailoring, Cold Mail, Application Queue).
Completely eliminates continuous database polling while preserving Supabase as the system of record.
"""

import asyncio
import logging
import os
import sys
import time
from pathlib import Path
from typing import Dict, Any, Optional

# Ensure workspace root is in sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from shared.redis_event_bus import (
    event_bus,
    STREAM_PIPELINE,
    GROUP_FILTER,
    GROUP_ENRICHMENT,
    GROUP_RESUME,
    GROUP_COLD_MAIL,
    GROUP_APPLICATION,
    EVENT_JOB_SCRAPED,
    EVENT_JOB_APPROVED,
    EVENT_JOB_REJECTED,
    EVENT_JOB_ENRICHED,
    EVENT_RESUME_TAILORED,
    EVENT_COLD_MAIL_DRAFTED,
    EVENT_APPLICATION_SUBMITTED
)
from shared.supabase_client import SupabaseManager

logger = logging.getLogger("EventOrchestrator")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


class EventOrchestrator:
    """Coordinates event-driven processing across all agent sub-systems."""

    def __init__(self, consumer_id: Optional[str] = None):
        self.consumer_id = consumer_id or f"worker-{os.getpid()}"
        self.sb_mgr = SupabaseManager()
        self.supabase = self.sb_mgr.get_client()

        # Lazy agent services
        self._filter_service = None
        self._enrichment_service = None
        self._resume_service = None
        self._cold_mailer_service = None
        self._queue_mgr = None

    @property
    def filter_service(self):
        if not self._filter_service:
            from job_filter_agent.service import JobFilterService
            self._filter_service = JobFilterService()
        return self._filter_service

    @property
    def enrichment_service(self):
        if not self._enrichment_service:
            from job_enrichment_system.service import JobEnrichmentService
            self._enrichment_service = JobEnrichmentService()
        return self._enrichment_service

    @property
    def resume_service(self):
        if not self._resume_service:
            from job_resume_tailor_agent.service import ResumeTailorService
            self._resume_service = ResumeTailorService()
        return self._resume_service

    @property
    def cold_mailer_service(self):
        if not self._cold_mailer_service:
            from job_cold_mailer_agent.service import ColdMailerService
            self._cold_mailer_service = ColdMailerService()
        return self._cold_mailer_service

    @property
    def queue_mgr(self):
        if not self._queue_mgr:
            from shared.queue_manager import ResilientQueueManager
            self._queue_mgr = ResilientQueueManager()
        return self._queue_mgr

    # -------------------------------------------------------------
    # Gating & Pipeline State Enforcement (PROCESSING, PAUSED, ERRORED, COMPLETE)
    # -------------------------------------------------------------

    def _check_job_gating(self, job_id: str, stage_name: str) -> Optional[Dict[str, Any]]:
        """
        Checks if a job is eligible to proceed to stage_name.
        If status is PAUSED, ERRORED, or COMPLETE: returns None (aborting execution).
        If status is PROCESSING: records active stage and proceeds.
        """
        try:
            res = self.supabase.table("job_postings").select("id, status, decision, metadata").eq("id", job_id).limit(1).execute()
            if not res.data:
                logger.warning("Job %s not found; skipping %s", job_id, stage_name)
                return None
            j = res.data[0]
            status = (j.get("status") or "").upper()

            if status == "PAUSED":
                logger.info("Job %s is PAUSED; stage '%s' will not execute.", job_id, stage_name)
                return None
            if status == "ERRORED":
                logger.info("Job %s is in ERRORED state; stage '%s' will not execute.", job_id, stage_name)
                return None
            if status == "COMPLETE":
                logger.info("Job %s is already COMPLETE; skipping stage '%s'.", job_id, stage_name)
                return None

            # Mark as PROCESSING if not already, and track current node
            meta = j.get("metadata") or {}
            meta["current_node"] = stage_name
            self.supabase.table("job_postings").update({
                "status": "PROCESSING",
                "metadata": meta
            }).eq("id", job_id).execute()
            j["status"] = "PROCESSING"
            return j
        except Exception as e:
            logger.error("Error checking gating for %s: %s", job_id, e)
            return None

    def _can_handoff_to_next(self, job_id: str, current_stage: str) -> bool:
        """
        Checks if the job is still allowed to transition to downstream nodes.
        If user paused the job while this node was running, halts handoff!
        """
        try:
            res = self.supabase.table("job_postings").select("status").eq("id", job_id).limit(1).execute()
            if not res.data:
                return False
            status = (res.data[0].get("status") or "").upper()
            if status == "PAUSED":
                logger.info("Job %s was PAUSED during %s; halting autonomous handoff to next nodes.", job_id, current_stage)
                return False
            if status == "ERRORED":
                logger.info("Job %s was ERRORED during %s; halting autonomous handoff.", job_id, current_stage)
                return False
            return True
        except Exception as e:
            logger.error("Error checking handoff for %s: %s", job_id, e)
            return False

    def mark_job_errored(self, job_id: str, stage_name: str, error: Exception) -> None:
        """Marks a job as ERRORED so downstream nodes do not execute."""
        try:
            res = self.supabase.table("job_postings").select("metadata").eq("id", job_id).limit(1).execute()
            meta = (res.data[0].get("metadata") or {}) if res.data else {}
            meta["last_error"] = {
                "stage": stage_name,
                "error": str(error),
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            }
            self.supabase.table("job_postings").update({
                "status": "ERRORED",
                "metadata": meta
            }).eq("id", job_id).execute()
            logger.error("Job %s marked ERRORED at stage %s: %s", job_id, stage_name, error)
        except Exception as e:
            logger.error("Failed to mark job %s errored: %s", job_id, e)

    # -------------------------------------------------------------
    # Handlers for Each Pipeline Event
    # -------------------------------------------------------------

    def process_filter_event(self, msg_id: str, payload: Dict[str, Any], attempts: int) -> None:
        """Processes job.scraped event: runs AI/regex filter."""
        job_id = payload.get("job_id")
        if not job_id:
            event_bus.ack(GROUP_FILTER, msg_id)
            return

        # Gating check: only execute if job is PROCESSING (not PAUSED or ERRORED)
        job_record = self._check_job_gating(job_id, "filter")
        if not job_record:
            event_bus.ack(GROUP_FILTER, msg_id)
            return

        logger.info("[FILTER STEP] Evaluating job: %s", job_id)
        try:
            # Load full job details from Supabase
            res = self.supabase.table("job_postings").select("*, companies(*)").eq("id", job_id).limit(1).execute()
            if not res.data:
                logger.warning("Job %s not found in DB; acknowledging message", job_id)
                event_bus.ack(GROUP_FILTER, msg_id)
                return

            j = res.data[0]
            # Skip if already evaluated
            if j.get("decision"):
                logger.info("Job %s already has decision '%s'; skipping filter", job_id, j.get("decision"))
                event_bus.ack(GROUP_FILTER, msg_id)
                return

            comp_name = (
                j.get("companies", {}).get("name")
                if isinstance(j.get("companies"), dict)
                else j.get("company_name", "")
            )
            job_dict = {
                "source": j.get("source", "linkedin"),
                "source_job_id": j.get("source_job_id") or str(j.get("id")),
                "title": j.get("title", ""),
                "company_name": comp_name,
                "jrd_text": j.get("jrd_text", ""),
                "apply_url": j.get("apply_url"),
                "metadata": j.get("metadata") or {}
            }

            decision = self.filter_service.filter_and_record_job(job_id, job_dict)
            logger.info("[FILTER STEP] Job %s -> Decision: %s [%s]", job_id, decision.decision, decision.reason)

            # Check if job was paused while filter was running
            if not self._can_handoff_to_next(job_id, "filter"):
                event_bus.ack(GROUP_FILTER, msg_id)
                return

            if decision.decision == "YES":
                event_bus.publish(EVENT_JOB_APPROVED, {
                    "job_id": job_id,
                    "title": job_dict["title"],
                    "company": comp_name,
                    "tier": decision.company_tier,
                    "yoe": decision.extracted_yoe
                })
            else:
                # If filtered as NO, mark COMPLETE as pipeline has reached terminal state
                self.supabase.table("job_postings").update({"status": "COMPLETE"}).eq("id", job_id).execute()
                event_bus.publish(EVENT_JOB_REJECTED, {
                    "job_id": job_id,
                    "reason": decision.reason
                })

            event_bus.ack(GROUP_FILTER, msg_id)
        except Exception as e:
            self.mark_job_errored(job_id, "filter", e)
            event_bus.handle_failure(GROUP_FILTER, msg_id, EVENT_JOB_SCRAPED, payload, attempts, e)

    def process_enrichment_event(self, msg_id: str, payload: Dict[str, Any], attempts: int) -> None:
        """Processes job.approved event: scouts recruiter contacts and verified emails."""
        job_id = payload.get("job_id")
        if not job_id:
            event_bus.ack(GROUP_ENRICHMENT, msg_id)
            return

        # Gating check: only execute if job is PROCESSING (not PAUSED or ERRORED)
        if not self._check_job_gating(job_id, "enrichment"):
            event_bus.ack(GROUP_ENRICHMENT, msg_id)
            return

        logger.info("[ENRICHMENT STEP] Scouting recruiters & emails for job: %s", job_id)
        try:
            result = self.enrichment_service.enrich_job(job_id)
            state = result.get("enrichment_state", "UNKNOWN")
            emails_count = result.get("emails_found", 0)
            contacts_count = result.get("contacts_count", 0)
            logger.info("[ENRICHMENT STEP] Job %s -> Outcome: %s (%d contacts, %d emails)", job_id, state, contacts_count, emails_count)

            # Check if job was paused while enrichment was running
            if not self._can_handoff_to_next(job_id, "enrichment"):
                event_bus.ack(GROUP_ENRICHMENT, msg_id)
                return

            # Fan-out event to downstream agents
            event_bus.publish(EVENT_JOB_ENRICHED, {
                "job_id": job_id,
                "state": state,
                "emails_count": emails_count,
                "contacts_count": contacts_count
            })

            event_bus.ack(GROUP_ENRICHMENT, msg_id)
        except Exception as e:
            self.mark_job_errored(job_id, "enrichment", e)
            event_bus.handle_failure(GROUP_ENRICHMENT, msg_id, EVENT_JOB_APPROVED, payload, attempts, e)

    def process_resume_event(self, msg_id: str, payload: Dict[str, Any], attempts: int) -> None:
        """Processes job.enriched event: tailors ATS resume PDF."""
        job_id = payload.get("job_id")
        if not job_id:
            event_bus.ack(GROUP_RESUME, msg_id)
            return

        # Gating check: only execute if job is PROCESSING (not PAUSED or ERRORED)
        if not self._check_job_gating(job_id, "resume"):
            event_bus.ack(GROUP_RESUME, msg_id)
            return

        logger.info("[RESUME STEP] Tailoring resume for job: %s", job_id)
        try:
            res = self.resume_service.tailor_for_job(job_id)
            status = res.get("status")
            if status in ["success", "skipped", "already_tailored"]:
                logger.info("[RESUME STEP] Job %s -> %s (%s)", job_id, status, res.get("subtype", ""))
                
                # Check if job was paused while resume tailoring was running
                if not self._can_handoff_to_next(job_id, "resume"):
                    event_bus.ack(GROUP_RESUME, msg_id)
                    return

                event_bus.publish(EVENT_RESUME_TAILORED, {
                    "job_id": job_id,
                    "status": status,
                    "subtype": res.get("subtype")
                })
                event_bus.ack(GROUP_RESUME, msg_id)
            else:
                raise RuntimeError(res.get("message") or "Resume tailoring failed")
        except Exception as e:
            self.mark_job_errored(job_id, "resume", e)
            event_bus.handle_failure(GROUP_RESUME, msg_id, EVENT_JOB_ENRICHED, payload, attempts, e)

    def process_cold_mail_event(self, msg_id: str, payload: Dict[str, Any], attempts: int) -> None:
        """Processes job.enriched event: generates Gmail cold outreach draft if emails exist."""
        job_id = payload.get("job_id")
        if not job_id:
            event_bus.ack(GROUP_COLD_MAIL, msg_id)
            return

        # Gating check: only execute if job is PROCESSING (not PAUSED or ERRORED)
        if not self._check_job_gating(job_id, "cold_mail"):
            event_bus.ack(GROUP_COLD_MAIL, msg_id)
            return

        emails_count = payload.get("emails_count", 0)
        state = payload.get("state")

        # If no verified emails, skip cold mailing safely
        if emails_count == 0 or state in ["NOT_EXPOSED", "UNKNOWN_COMPANY"]:
            logger.info("[COLD MAIL STEP] Job %s: Skipped cold email (No verified corporate email found, state: %s)", job_id, state)
            event_bus.ack(GROUP_COLD_MAIL, msg_id)
            return

        logger.info("[COLD MAIL STEP] Drafting cold email for job: %s", job_id)
        try:
            res = self.cold_mailer_service.draft_for_job(job_id)
            status = res.get("status")
            if status in ["success", "skipped", "already_drafted"]:
                logger.info("[COLD MAIL STEP] Job %s -> %s (Draft ID: %s)", job_id, status, res.get("draft_id", "-"))
                
                # Check if job was paused while cold mail was running
                if not self._can_handoff_to_next(job_id, "cold_mail"):
                    event_bus.ack(GROUP_COLD_MAIL, msg_id)
                    return

                event_bus.publish(EVENT_COLD_MAIL_DRAFTED, {
                    "job_id": job_id,
                    "draft_id": res.get("draft_id")
                })
                event_bus.ack(GROUP_COLD_MAIL, msg_id)
            else:
                raise RuntimeError(res.get("message") or "Cold mail drafting failed")
        except Exception as e:
            self.mark_job_errored(job_id, "cold_mail", e)
            event_bus.handle_failure(GROUP_COLD_MAIL, msg_id, EVENT_JOB_ENRICHED, payload, attempts, e)

    def process_application_event(self, msg_id: str, payload: Dict[str, Any], attempts: int) -> None:
        """Processes job.enriched event: enqueues application task for CDP browser worker."""
        job_id = payload.get("job_id")
        if not job_id:
            event_bus.ack(GROUP_APPLICATION, msg_id)
            return

        # Gating check: only execute if job is PROCESSING (not PAUSED or ERRORED)
        if not self._check_job_gating(job_id, "application"):
            event_bus.ack(GROUP_APPLICATION, msg_id)
            return

        logger.info("[APPLICATION STEP] Enqueueing application task for job: %s", job_id)
        try:
            res = self.supabase.table("job_postings").select("apply_url, apply_type, company_name, companies(name), resume_tailored").eq("id", job_id).limit(1).execute()
            if res.data:
                j = res.data[0]
                apply_url = j.get("apply_url")
                apply_type = j.get("apply_type", "")
                comp_name = (j.get("companies") or {}).get("name") if isinstance(j.get("companies"), dict) else (j.get("company_name") or "")
                
                from shared.application_skip_rules import evaluate_skip
                should_skip, skip_reason = evaluate_skip(apply_url, apply_type, comp_name)
                if should_skip:
                    logger.info("[APPLICATION STEP] Skipping job %s: %s", job_id, skip_reason)
                    event_bus.ack(GROUP_APPLICATION, msg_id)
                    return

                if apply_url:
                    task = self.queue_mgr.enqueue_application_task(
                        job_url=apply_url,
                        job_posting_id=job_id,
                        priority=1
                    )
                    logger.info("[APPLICATION STEP] Job %s enqueued into task_queue as task_id: %s", job_id, task.get("task_id"))
            event_bus.ack(GROUP_APPLICATION, msg_id)
        except Exception as e:
            self.mark_job_errored(job_id, "application", e)
            event_bus.handle_failure(GROUP_APPLICATION, msg_id, EVENT_JOB_ENRICHED, payload, attempts, e)

    # -------------------------------------------------------------
    # Startup Reconciliation Pass
    # -------------------------------------------------------------

    def reconcile_pending_pipeline(self) -> Dict[str, int]:
        """
        Runs a single startup query to find any interrupted jobs in Supabase
        and seeds them into the event stream, ensuring self-healing recovery.
        """
        stats = {"reconciled_filter": 0, "reconciled_enrich": 0}
        logger.info("Running pipeline reconciliation pass...")

        try:
            # 1. Jobs with status SCRAPED but decision is null
            scraped_res = (
                self.supabase.table("job_postings")
                .select("id, source_job_id, title, company_name")
                .eq("status", "SCRAPED")
                .is_("decision", "null")
                .limit(50)
                .execute()
            )
            for j in (scraped_res.data or []):
                msg_id = event_bus.publish(EVENT_JOB_SCRAPED, {
                    "job_id": j["id"],
                    "source_job_id": j.get("source_job_id"),
                    "title": j.get("title"),
                    "company": j.get("company_name")
                })
                if msg_id:
                    stats["reconciled_filter"] += 1

            # 2. Jobs with decision YES but is_enriched False and not yet attempted
            approved_res = (
                self.supabase.table("job_postings")
                .select("id, title, company_name, metadata")
                .eq("decision", "YES")
                .eq("is_enriched", False)
                .limit(50)
                .execute()
            )
            for j in (approved_res.data or []):
                meta = j.get("metadata") or {}
                if not meta.get("enrichment_attempted"):
                    msg_id = event_bus.publish(EVENT_JOB_APPROVED, {
                        "job_id": j["id"],
                        "title": j.get("title"),
                        "company": j.get("company_name")
                    })
                    if msg_id:
                        stats["reconciled_enrich"] += 1

            logger.info("Reconciliation complete: %d queued for filter, %d queued for enrichment", stats["reconciled_filter"], stats["reconciled_enrich"])
        except Exception as e:
            logger.error("Error during reconciliation pass: %s", e)

        return stats

    # -------------------------------------------------------------
    # Continuous Event Listeners
    # -------------------------------------------------------------

    def listen_and_process(self, group: str, expected_event_type: str, handler_fn, worker_name: Optional[str] = None) -> None:
        """Single loop listener for a specific consumer group, filtering by expected event type."""
        w_name = worker_name or group.replace("group:", "")
        cid = f"{w_name}-{os.getpid()}"
        logger.info("Starting listener for group '%s' (consumer: %s, target event: %s)", group, cid, expected_event_type)
        while True:
            try:
                event = event_bus.read_next_event(group, cid, block_ms=3000)
                if event:
                    msg_id, event_type, payload, attempts = event
                    if event_type != expected_event_type:
                        # Event not relevant for this stage worker; ACK and skip immediately
                        event_bus.ack(group, msg_id)
                        continue
                    handler_fn(msg_id, payload, attempts)
                else:
                    time.sleep(0.1)
            except KeyboardInterrupt:
                logger.info("Listener for group '%s' stopped by user.", group)
                break
            except Exception as e:
                logger.error("Unexpected listener error in group '%s': %s", group, e)
                time.sleep(2.0)

    def run_worker(self, worker_type: str) -> None:
        """Runs a single worker for a specific agent group."""
        workers_map = {
            "filter": ("FilterWorker", GROUP_FILTER, EVENT_JOB_SCRAPED, self.process_filter_event),
            "enrichment": ("EnrichmentWorker", GROUP_ENRICHMENT, EVENT_JOB_APPROVED, self.process_enrichment_event),
            "resume": ("ResumeWorker", GROUP_RESUME, EVENT_JOB_ENRICHED, self.process_resume_event),
            "cold_mail": ("ColdMailWorker", GROUP_COLD_MAIL, EVENT_JOB_ENRICHED, self.process_cold_mail_event),
            "application": ("ApplicationWorker", GROUP_APPLICATION, EVENT_JOB_ENRICHED, self.process_application_event)
        }
        key = worker_type.lower().strip()
        if key not in workers_map:
            raise ValueError(f"Unknown worker type '{worker_type}'. Choices: {list(workers_map.keys())}")

        name, group, expected_event, handler = workers_map[key]
        logger.info("Starting single event worker [%s] on queue/group '%s'...", name, group)
        self.listen_and_process(group, expected_event, handler, worker_name=name)

    def run_all(self, reconcile: bool = True, with_apply_worker: bool = True) -> None:
        """Runs all pipeline event listeners concurrently using non-blocking threaded workers."""
        import threading
        import socket

        if reconcile:
            self.reconcile_pending_pipeline()

        logger.info("Starting all event-driven pipeline workers on Redis Streams...")

        workers = [
            ("FilterWorker", GROUP_FILTER, EVENT_JOB_SCRAPED, self.process_filter_event),
            ("EnrichmentWorker", GROUP_ENRICHMENT, EVENT_JOB_APPROVED, self.process_enrichment_event),
            ("ResumeWorker", GROUP_RESUME, EVENT_JOB_ENRICHED, self.process_resume_event),
            ("ColdMailWorker", GROUP_COLD_MAIL, EVENT_JOB_ENRICHED, self.process_cold_mail_event),
            ("ApplicationWorker", GROUP_APPLICATION, EVENT_JOB_ENRICHED, self.process_application_event)
        ]

        threads = []
        for name, group, expected_event, handler in workers:
            t = threading.Thread(
                target=self.listen_and_process,
                args=(group, expected_event, handler, name),
                name=name,
                daemon=True
            )
            t.start()
            threads.append(t)
            logger.info("Spawned worker thread: %s", name)

        if with_apply_worker:
            try:
                from job_application_agent.src.worker import CapacityAwareWorker
                apply_worker = CapacityAwareWorker(
                    worker_id=f"apply-{socket.gethostname()}-{os.getpid()}",
                    port=9222,
                    poll_interval_seconds=5,
                    cooldown_seconds=5
                )
                apply_t = threading.Thread(
                    target=apply_worker.run,
                    name="BrowserApplyWorker",
                    daemon=True
                )
                apply_t.start()
                threads.append(apply_t)
                logger.info("Spawned worker thread: BrowserApplyWorker (pull-based CDP worker on port 9222)")
            except Exception as e:
                logger.warning("Could not spawn BrowserApplyWorker in orchestrator: %s", e)

        logger.info("Event-driven pipeline is ACTIVE and listening on Upstash Redis.")
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            logger.info("Shutting down pipeline workers...")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Pipeline Event Orchestrator")
    parser.add_argument("--reconcile", action="store_true", help="Run reconciliation pass on startup (default: True)")
    parser.add_argument("--no-reconcile", action="store_false", dest="reconcile")
    parser.set_defaults(reconcile=True)
    args = parser.parse_args()

    orchestrator = EventOrchestrator()
    orchestrator.run_all(reconcile=args.reconcile)
