"""
Shared Resilient Task Queue Manager for Job Application Ecosystem.
Supports atomic task claims, stage transitions, and intelligent error classification:
- Distinguishes between retryable (transient network, rate limit, timeout)
  and non-retryable errors (job closed, expired requisition, missing profile data).
- Automatically assigns the global system mode (dev vs prod) to all tasks.
"""

import logging
import time
from typing import Dict, Any, List, Optional, Tuple
from supabase import Client

from .supabase_client import SupabaseManager
from .system_mode import get_global_system_mode

logger = logging.getLogger("QueueManager")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


def classify_error(error: Any) -> Tuple[bool, str]:
    """
    Classifies an error into: (is_retryable, error_category).
    Only retries for reasonable cause errors that can be cured by a retry.
    """
    err_str = str(error).lower()

    # 1. Retryable / Transient Failures (Check browser / network glitches first)
    if any(k in err_str for k in ["cdp", "devtools", "connection closed", "broken pipe", "target closed", "browser disconnected"]):
        return True, "CDP_BROWSER_GLITCH"

    if any(k in err_str for k in ["rate limit", "429", "too many requests"]):
        return True, "RATE_LIMIT"

    if any(k in err_str for k in ["timeout", "timed out", "504", "gateway timeout"]):
        return True, "NETWORK_TIMEOUT"

    if any(k in err_str for k in ["500", "502", "503", "internal server error", "service unavailable"]):
        return True, "SERVICE_UNAVAILABLE"

    # 2. Non-retryable / Permanent Failures
    if any(k in err_str for k in ["404", "not found", "job closed", "position closed", "opening closed", "requisition closed", "expired", "no longer accepting", "job_closed"]):
        return False, "EXPIRED_REQUISITION"

    if any(k in err_str for k in ["missing_data", "missing profile", "unanswered required", "unsupported portal"]):
        return False, "NON_CURABLE_DATA_ERROR"

    if any(k in err_str for k in ["invalid url", "bad scheme", "malformed"]):
        return False, "INVALID_URL"

    # Default to non-retryable if unknown to avoid infinite loops
    return False, "UNKNOWN_NON_RETRYABLE"


class ResilientQueueManager:
    """Manages pull-based task processing with resilient retries and state tracing."""

    def __init__(self):
        self.mgr = SupabaseManager()
        self.supabase: Client = self.mgr.get_client(use_service_role=True)

    def enqueue_application_task(
        self,
        job_url: str,
        resume_url: Optional[str] = None,
        job_posting_id: Optional[str] = None,
        priority: int = 1,
        mode_override: Optional[str] = None,
        force: bool = False
    ) -> Dict[str, Any]:
        """
        Enqueues an application task into task_queue.
        Inherits the global system mode (dev vs prod) unless explicitly overridden.
        If force is True, bypasses idempotency checks and creates a fresh task.
        """
        # Idempotency check: prevent duplicate task queue entries if currently in QUEUED or PROCESSING
        if not force:
            try:
                existing = (
                    self.supabase.table("task_queue")
                    .select("*")
                    .eq("job_url", job_url)
                    .in_("status", ["QUEUED", "PROCESSING"])
                    .limit(1)
                    .execute()
                )
                if existing.data and len(existing.data) > 0:
                    logger.info("Application task for %s is already active (%s); skipping duplicate enqueue", job_url, existing.data[0].get("status"))
                    return existing.data[0]
            except Exception as q_check_err:
                logger.debug("Task queue check error (continuing): %s", q_check_err)

        global_mode = mode_override or get_global_system_mode()
        task_id = f"task_{int(time.time() * 1000)}"

        payload = {
            "task_id": task_id,
            "job_url": job_url,
            "mode": global_mode,
            "resume_url": resume_url,
            "status": "QUEUED",
            "priority": priority,
            "attempts": 0,
            "max_attempts": 3,
            "stage": "APPLICATION",
            "retryable": True,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }

        res = self.supabase.table("task_queue").insert(payload).execute()
        logger.info("Enqueued application task %s for %s (Mode: %s)", task_id, job_url, global_mode)
        return res.data[0] if res.data else payload

    def claim_task(
        self,
        worker_id: str,
        stage: str = "APPLICATION"
    ) -> Optional[Dict[str, Any]]:
        """
        Atomically claims the highest priority pending task from task_queue.
        """
        res = (
            self.supabase.table("task_queue")
            .select("*")
            .eq("status", "QUEUED")
            .eq("stage", stage)
            .order("priority", desc=True)
            .order("created_at", desc=False)
            .limit(1)
            .execute()
        )

        tasks = res.data or []
        if not tasks:
            return None

        task = tasks[0]
        task_id = task["task_id"]
        attempts = (task.get("attempts") or 0) + 1

        # Atomically mark as PROCESSING
        update_res = (
            self.supabase.table("task_queue")
            .update({
                "status": "PROCESSING",
                "claimed_by": worker_id,
                "claimed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "attempts": attempts
            })
            .eq("task_id", task_id)
            .eq("status", "QUEUED")
            .execute()
        )

        if update_res.data and len(update_res.data) > 0:
            claimed_task = update_res.data[0]
            logger.info("Worker '%s' claimed task %s (Attempt %d/%d)", worker_id, task_id, attempts, task.get("max_attempts", 3))
            return claimed_task

        return None

    def complete_task(self, task_id: str, summary: Optional[str] = None) -> bool:
        """Marks a task as successfully COMPLETED."""
        try:
            self.supabase.table("task_queue").update({
                "status": "COMPLETED",
                "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "error_message": None
            }).eq("task_id", task_id).execute()
            logger.info("Task %s marked COMPLETED", task_id)
            return True
        except Exception as e:
            logger.error("Failed to complete task %s: %s", task_id, e)
            return False

    def fail_task(self, task_id: str, error: Any) -> Dict[str, Any]:
        """
        Fails a task with intelligent retry evaluation.
        If the error is retryable and attempts < max_attempts, re-queues the task.
        Otherwise marks as FAILED permanently.
        """
        is_retryable, category = classify_error(error)
        err_msg = str(error)

        # Check current attempt count
        res = self.supabase.table("task_queue").select("attempts, max_attempts").eq("task_id", task_id).execute()
        curr_attempts = 1
        max_attempts = 3
        if res.data and len(res.data) > 0:
            curr_attempts = res.data[0].get("attempts") or 1
            max_attempts = res.data[0].get("max_attempts") or 3

        should_retry = is_retryable and (curr_attempts < max_attempts)

        new_status = "QUEUED" if should_retry else "FAILED"

        update_payload = {
            "status": new_status,
            "retryable": should_retry,
            "last_error_category": category,
            "error_message": f"[{category}] {err_msg[:300]}",
            "claimed_by": None if should_retry else "abandoned",
            "completed_at": None if should_retry else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }

        self.supabase.table("task_queue").update(update_payload).eq("task_id", task_id).execute()

        if should_retry:
            logger.warning("Task %s encountered retryable error [%s]. Re-queued for retry (%d/%d)", task_id, category, curr_attempts, max_attempts)
        else:
            logger.error("Task %s failed permanently [%s]. Non-retryable or max attempts exhausted.", task_id, category)

        return {
            "task_id": task_id,
            "status": new_status,
            "retryable": should_retry,
            "category": category,
            "attempts": curr_attempts
        }
