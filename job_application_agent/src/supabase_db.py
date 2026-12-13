import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple

from supabase import create_client, Client
from postgrest.exceptions import APIError

from .config import config

logger = logging.getLogger(__name__)

SUPABASE_URL = config.supabase_url
SUPABASE_KEY = config.supabase_key


class SupabaseJobDatabase:
    """
    Supabase persistent database manager.
    Stores tasks, layered artifacts, and pull-based worker queues.
    Operates 100% directly against Supabase without SQLite.
    """

    def __init__(
        self,
        supabase_url: Optional[str] = None,
        supabase_key: Optional[str] = None
    ):
        self.supabase_url = supabase_url or config.supabase_url
        self.supabase_key = supabase_key or config.supabase_key
        self.client: Client = create_client(self.supabase_url, self.supabase_key)

    def _write_resilient(self, write_fn, data: Dict[str, Any]) -> None:
        """
        Calls write_fn(data). If Postgrest rejects because a column doesn't exist
        yet in the remote schema (PGRST204), strips that one column and retries.
        """
        attempt = dict(data)
        for _ in range(len(attempt) + 1):
            try:
                write_fn(attempt)
                return
            except APIError as api_err:
                msg = str(api_err)
                if "PGRST204" in msg:
                    match = re.search(r"'([^']+)' column", msg)
                    col = match.group(1) if match else None
                    if col and col in attempt:
                        logger.warning("Supabase table is missing column '%s' — writing without it.", col)
                        attempt.pop(col)
                        continue
                raise
        raise RuntimeError("Could not write to Supabase after stripping unknown columns")

    def create_task(
        self,
        task_id: str,
        job_url: str,
        portal_family: str,
        mode: str = "test",
        status: str = "QUEUED",
        profile_snapshot: Optional[Dict[str, Any]] = None,
        resume_url: Optional[str] = None,
        model: Optional[str] = None,
        engine: Optional[str] = None
    ) -> None:
        """Creates or upserts task record directly in Supabase."""
        now = datetime.now(timezone.utc).isoformat()
        data = {
            "id": task_id,
            "timestamp": now,
            "job_url": job_url,
            "portal_family": portal_family,
            "mode": mode,
            "status": status,
            "profile_snapshot": profile_snapshot or {},
            "resume_url": resume_url or "",
            "model": model or (profile_snapshot or {}).get("_model", ""),
            "engine": engine or (profile_snapshot or {}).get("_engine", ""),
            "updated_at": now
        }
        try:
            self._write_resilient(lambda d: self.client.table("tasks").upsert(d).execute(), data)
        except Exception as e:
            logger.error("Supabase create_task error for %s: %s", task_id, e)

    def update_task_progress(
        self,
        task_id: str,
        status: str,
        duration_seconds: float,
        usage: Dict[str, int],
        cost_usd: float = 0.0,
        summary: str = "",
        model: Optional[str] = None,
        engine: Optional[str] = None
    ) -> None:
        """Updates task progress, token usage, and summary directly in Supabase."""
        now = datetime.now(timezone.utc).isoformat()
        data = {
            "status": status,
            "duration_seconds": duration_seconds,
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "thinking_tokens": usage.get("thinking_tokens", 0),
            "cache_read_tokens": usage.get("cache_read_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
            "cost_usd": cost_usd,
            "summary": summary,
            "updated_at": now
        }
        if model:
            data["model"] = model
        if engine:
            data["engine"] = engine
        try:
            self._write_resilient(lambda d: self.client.table("tasks").update(d).eq("id", task_id).execute(), data)
        except Exception as e:
            logger.error("Supabase update_task_progress error for %s: %s", task_id, e)

    def add_task_artifact(
        self,
        task_id: str,
        artifact_type: str,
        file_name: str,
        relative_path: str,
        s3_key: Optional[str] = None,
        s3_url: Optional[str] = None
    ) -> None:
        """Registers a task artifact in Supabase task_artifacts table."""
        data = {
            "task_id": task_id,
            "artifact_type": artifact_type,
            "file_name": file_name,
            "relative_path": relative_path,
            "s3_key": s3_key or "",
            "s3_url": s3_url or ""
        }
        try:
            self.client.table("task_artifacts").insert(data).execute()
        except Exception as e:
            logger.error("Supabase add_task_artifact error: %s", e)

    def get_task_detail(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves full details and artifacts for a task from Supabase, ensuring fresh active S3 URLs."""
        try:
            res = self.client.table("tasks").select("*").eq("id", task_id).limit(1).execute()
            if not res.data:
                return None
            task = res.data[0]
            art_res = self.client.table("task_artifacts").select("*").eq("task_id", task_id).execute()
            artifacts = art_res.data or []
            try:
                from .s3_store import S3Store
                s3 = S3Store()
                for art in artifacts:
                    s3_key = art.get("s3_key")
                    if s3_key:
                        fresh_url = s3.get_presigned_url(s3_key)
                        if fresh_url:
                            art["s3_url"] = fresh_url
            except Exception as s3_err:
                logger.debug("On-demand S3 URL refresh notice: %s", s3_err)
            task["artifacts"] = artifacts
            return task
        except Exception as e:
            logger.error("Supabase get_task_detail error for %s: %s", task_id, e)
            return None

    def get_tasks_paginated(
        self,
        page: int = 1,
        page_size: int = 10,
        status: Optional[str] = None
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Returns paginated task list from Supabase."""
        try:
            start = (page - 1) * page_size
            end = start + page_size - 1
            query = self.client.table("tasks").select("*", count="exact").neq("status", "SYSTEM")
            if status:
                query = query.eq("status", status)
            res = query.order("timestamp", desc=True).range(start, end).execute()
            total = res.count or len(res.data or [])
            return res.data or [], total
        except Exception as e:
            logger.error("Supabase get_tasks_paginated error: %s", e)
            return [], 0

    def get_aggregate_stats(self) -> Dict[str, Any]:
        """Calculates aggregate system metrics directly from Supabase tasks table."""
        try:
            res = self.client.table("tasks").select("status, duration_seconds, total_tokens, input_tokens, output_tokens, thinking_tokens, cache_read_tokens").neq("status", "SYSTEM").execute()
            rows = res.data or []
            total = len(rows)
            ready = sum(1 for r in rows if r.get("status") == "READY_FOR_REVIEW")
            submitted = sum(1 for r in rows if r.get("status") == "SUBMITTED")
            blocked = sum(1 for r in rows if (r.get("status") or "").startswith("BLOCKED_"))
            avg_dur = sum(r.get("duration_seconds", 0) or 0 for r in rows) / max(total, 1)

            ready_or_submitted = ready + submitted
            tot_tokens = sum(r.get("total_tokens", 0) or 0 for r in rows)
            tot_in = sum(r.get("input_tokens", 0) or 0 for r in rows)
            tot_out = sum(r.get("output_tokens", 0) or 0 for r in rows)
            tot_think = sum(r.get("thinking_tokens", 0) or 0 for r in rows)
            tot_cache = sum(r.get("cache_read_tokens", 0) or 0 for r in rows)

            return {
                "total_runs": total,
                "total_applications": total,
                "ready_for_review": ready,
                "submitted": submitted,
                "successful_runs": ready_or_submitted,
                "blocked": blocked,
                "blocked_runs": blocked,
                "success_rate": round(ready_or_submitted / max(total, 1) * 100, 1),
                "avg_duration_seconds": round(avg_dur, 1),
                "total_tokens": tot_tokens,
                "total_tokens_consumed": tot_tokens,
                "total_input_tokens": tot_in,
                "total_output_tokens": tot_out,
                "total_thinking_tokens": tot_think,
                "total_cache_read_tokens": tot_cache
            }
        except Exception as e:
            logger.error("Supabase get_aggregate_stats error: %s", e)
            return {
                "total_runs": 0, "total_applications": 0, "ready_for_review": 0, "submitted": 0,
                "successful_runs": 0, "blocked": 0, "blocked_runs": 0, "success_rate": 0.0,
                "avg_duration_seconds": 0.0, "total_tokens": 0, "total_tokens_consumed": 0,
                "total_input_tokens": 0, "total_output_tokens": 0, "total_thinking_tokens": 0,
                "total_cache_read_tokens": 0
            }

    # --- Pull-Based Queue Methods ---

    def enqueue_to_queue(
        self,
        job_url: str,
        mode: str = "test",
        resume_url: str = "",
        profile_override: Optional[Dict[str, Any]] = None,
        priority: int = 0,
        task_id: Optional[str] = None
    ) -> str:
        """Enqueues a job into public.task_queue table for worker pulling."""
        task_id = task_id or f"task_{int(datetime.now(timezone.utc).timestamp() * 1000)}"
        data = {
            "task_id": task_id,
            "job_url": job_url,
            "mode": mode,
            "resume_url": resume_url,
            "profile_override": profile_override or {},
            "status": "QUEUED",
            "priority": priority
        }
        try:
            self.client.table("task_queue").insert(data).execute()
        except Exception as e:
            logger.error("Supabase enqueue_to_queue error: %s", e)
        return task_id

    def claim_next_task(self, worker_id: str) -> Optional[Dict[str, Any]]:
        """Pulls and claims the next available QUEUED task with highest priority, ensuring the job posting is not PAUSED."""
        try:
            now = datetime.now(timezone.utc).isoformat()
            res = self.client.table("task_queue")\
                .select("*")\
                .eq("status", "QUEUED")\
                .order("priority", desc=True)\
                .order("created_at", desc=False)\
                .limit(10)\
                .execute()

            if not res.data:
                return None

            for candidate in res.data:
                job_url = candidate.get("job_url") or ""
                m = re.search(r"/view/(\d+)", job_url)
                s_id = m.group(1) if m else None
                try:
                    q = self.client.table("job_postings").select("id, status")
                    if s_id:
                        jp = q.eq("source_job_id", s_id).limit(1).execute()
                    else:
                        jp = q.eq("apply_url", job_url).limit(1).execute()
                    if jp.data:
                        job_status = (jp.data[0].get("status") or "").upper()
                        if job_status in ["PAUSED", "ERRORED", "COMPLETE"]:
                            continue
                except Exception as ex:
                    logger.debug("Error checking job_postings status for task %s: %s", candidate.get("id"), ex)

                update_res = self.client.table("task_queue")\
                    .update({
                        "status": "CLAIMED",
                        "claimed_by": worker_id,
                        "claimed_at": now,
                        "attempts": candidate.get("attempts", 0) + 1
                    })\
                    .eq("id", candidate["id"])\
                    .eq("status", "QUEUED")\
                    .execute()

                if update_res.data:
                    return update_res.data[0]
            return None
        except Exception as e:
            logger.error("Supabase claim_next_task error: %s", e)
            return None

    def complete_queued_task(
        self,
        task_id: str,
        status: str = "COMPLETED",
        error_message: Optional[str] = None
    ) -> None:
        """Marks a claimed task as COMPLETED or FAILED in task_queue."""
        now = datetime.now(timezone.utc).isoformat()
        update_data = {
            "status": status,
            "completed_at": now
        }
        if error_message:
            update_data["error_message"] = str(error_message)[:1000]
        try:
            self.client.table("task_queue").update(update_data).eq("task_id", task_id).execute()
        except Exception as e:
            logger.error("Supabase complete_queued_task error: %s", e)

    def get_queue_metrics(self) -> Dict[str, Any]:
        """Returns aggregate queue counts by status."""
        try:
            all_rows = self.client.table("task_queue").select("status").execute().data or []
            counts = {"QUEUED": 0, "CLAIMED": 0, "COMPLETED": 0, "FAILED": 0, "TOTAL": len(all_rows)}
            for r in all_rows:
                s = r.get("status", "QUEUED")
                counts[s] = counts.get(s, 0) + 1
            return counts
        except Exception as e:
            logger.error("Supabase get_queue_metrics error: %s", e)
            return {"QUEUED": 0, "CLAIMED": 0, "COMPLETED": 0, "FAILED": 0, "TOTAL": 0}

    def reclaim_stale_tasks(self, stale_threshold_seconds: int = 900) -> int:
        """Visibility timeout recovery for stale worker tasks."""
        try:
            from datetime import timedelta
            cutoff = (datetime.now(timezone.utc) - timedelta(seconds=stale_threshold_seconds)).isoformat()
            stale = self.client.table("task_queue")\
                .select("*")\
                .eq("status", "CLAIMED")\
                .lt("claimed_at", cutoff)\
                .execute().data or []

            reclaimed = 0
            for item in stale:
                attempts = item.get("attempts", 1)
                max_attempts = item.get("max_attempts", 3)
                if attempts >= max_attempts:
                    self.client.table("task_queue")\
                        .update({"status": "FAILED", "error_message": "Exceeded max attempts (stale worker timeout)"})\
                        .eq("id", item["id"])\
                        .execute()
                else:
                    self.client.table("task_queue")\
                        .update({"status": "QUEUED", "claimed_by": None, "claimed_at": None})\
                        .eq("id", item["id"])\
                        .execute()
                    reclaimed += 1
            return reclaimed
        except Exception as e:
            logger.error("Supabase reclaim_stale_tasks error: %s", e)
            return 0

    # ── Candidate Profile (Supabase-only) ───────────────────────────────────

    def get_profile_flat(self) -> Dict[str, Any]:
        """Returns the active candidate profile directly from Supabase."""
        from .profile_loader import load_candidate_profile
        return load_candidate_profile()

    def get_profile(self) -> List[Dict[str, Any]]:
        """Returns profile entries list directly from Supabase."""
        from .profile_loader import get_raw_profile_entries
        return get_raw_profile_entries()

    def save_profile(self, entries: list) -> int:
        """Saves profile entries directly to Supabase."""
        from .profile_loader import save_candidate_profile
        return save_candidate_profile(entries)

