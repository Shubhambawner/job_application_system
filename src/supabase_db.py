import json
import logging
import os
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple

from supabase import create_client, Client
from postgrest.exceptions import APIError

from .db import JobDatabase

logger = logging.getLogger(__name__)

# Credentials from dev_resources/supabase.md
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://pxvpyxgqfqucisffomzg.supabase.co")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "YOUR_SUPABASE_PUBLISHABLE_KEY")


class SupabaseJobDatabase:
    """
    Supabase persistent database manager.
    Stores tasks, layered artifacts, and pull-based worker queues.
    Includes seamless fallback to local SQLite if tables are not yet migrated.
    """

    def __init__(
        self,
        supabase_url: str = SUPABASE_URL,
        supabase_key: str = SUPABASE_KEY
    ):
        self.supabase_url = supabase_url
        self.supabase_key = supabase_key
        self.client: Client = create_client(supabase_url, supabase_key)
        self.sqlite_fallback = JobDatabase()
        self.supabase_available = True

    def _call_supabase(self, operation_fn, fallback_fn):
        """Attempts Supabase operation; falls back to SQLite on error."""
        if not self.supabase_available:
            return fallback_fn()
        try:
            return operation_fn()
        except APIError as api_err:
            # Table not found or permission error
            if "PGRST205" in str(api_err):
                logger.warning("Supabase table not found in schema cache. Using SQLite fallback.")
                self.supabase_available = False
            else:
                logger.error("Supabase APIError: %s. Using SQLite fallback.", api_err)
            return fallback_fn()
        except Exception as e:
            logger.warning("Supabase connection error: %s. Using SQLite fallback.", e)
            return fallback_fn()

    def create_task(
        self,
        task_id: str,
        job_url: str,
        portal_family: str,
        mode: str = "test",
        status: str = "QUEUED",
        profile_snapshot: Optional[Dict[str, Any]] = None,
        resume_url: Optional[str] = None
    ) -> None:
        """Creates or upserts task record."""
        # Always write to SQLite fallback first
        self.sqlite_fallback.create_task(
            task_id=task_id,
            job_url=job_url,
            portal_family=portal_family,
            mode=mode,
            status=status,
            profile_snapshot=profile_snapshot
        )

        def op():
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
                "updated_at": now
            }
            self.client.table("tasks").upsert(data).execute()

        self._call_supabase(op, lambda: None)

    def update_task_progress(
        self,
        task_id: str,
        status: str,
        duration_seconds: float,
        usage: Dict[str, int],
        cost_usd: float,
        summary: str = ""
    ) -> None:
        """Updates task progress, token usage, cost, and summary."""
        # Update SQLite fallback
        self.sqlite_fallback.update_task_progress(
            task_id=task_id,
            status=status,
            duration_seconds=duration_seconds,
            usage=usage,
            cost_usd=cost_usd,
            summary=summary
        )

        def op():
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
            self.client.table("tasks").update(data).eq("id", task_id).execute()

        self._call_supabase(op, lambda: None)

    def add_task_artifact(
        self,
        task_id: str,
        artifact_type: str,
        file_name: str,
        relative_path: str,
        s3_key: Optional[str] = None,
        s3_url: Optional[str] = None
    ) -> None:
        """Registers a task artifact with local and Cloudflare S3 paths."""
        self.sqlite_fallback.add_task_artifact(
            task_id=task_id,
            artifact_type=artifact_type,
            file_name=file_name,
            relative_path=relative_path
        )

        def op():
            data = {
                "task_id": task_id,
                "artifact_type": artifact_type,
                "file_name": file_name,
                "relative_path": relative_path,
                "s3_key": s3_key or "",
                "s3_url": s3_url or ""
            }
            self.client.table("task_artifacts").insert(data).execute()

        self._call_supabase(op, lambda: None)

    def get_task_detail(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves full details and artifacts for a task."""
        def op():
            res = self.client.table("tasks").select("*").eq("id", task_id).limit(1).execute()
            if not res.data:
                return None
            task = res.data[0]
            art_res = self.client.table("task_artifacts").select("*").eq("task_id", task_id).execute()
            task["artifacts"] = art_res.data
            return task

        return self._call_supabase(op, lambda: self.sqlite_fallback.get_task_detail(task_id))

    def get_tasks_paginated(
        self,
        page: int = 1,
        page_size: int = 10,
        status: Optional[str] = None
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Returns paginated task list."""
        def op():
            start = (page - 1) * page_size
            end = start + page_size - 1
            query = self.client.table("tasks").select("*", count="exact")
            if status:
                query = query.eq("status", status)
            res = query.order("timestamp", desc=True).range(start, end).execute()
            total = res.count or len(res.data)
            return res.data, total

        return self._call_supabase(op, lambda: self.sqlite_fallback.get_tasks_paginated(page, page_size, status))

    def get_aggregate_stats(self) -> Dict[str, Any]:
        """Calculates aggregate system metrics."""
        return self.sqlite_fallback.get_aggregate_stats()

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

        def op():
            data = {
                "task_id": task_id,
                "job_url": job_url,
                "mode": mode,
                "resume_url": resume_url,
                "profile_override": profile_override or {},
                "status": "QUEUED",
                "priority": priority
            }
            self.client.table("task_queue").insert(data).execute()
            return task_id

        return self._call_supabase(op, lambda: task_id)

    def claim_next_task(self, worker_id: str) -> Optional[Dict[str, Any]]:
        """
        Pulls and claims the next available QUEUED task with highest priority.
        Used by autonomous pull-based queue workers.
        """
        def op():
            now = datetime.now(timezone.utc).isoformat()
            # Fetch highest priority oldest queued task
            res = self.client.table("task_queue")\
                .select("*")\
                .eq("status", "QUEUED")\
                .order("priority", desc=True)\
                .order("created_at", desc=False)\
                .limit(1)\
                .execute()

            if not res.data:
                return None

            candidate = res.data[0]
            # Optimistically claim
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

        return self._call_supabase(op, lambda: None)

    def complete_queued_task(
        self,
        task_id: str,
        status: str = "COMPLETED",
        error_message: Optional[str] = None
    ) -> None:
        """Marks a claimed task as COMPLETED or FAILED in task_queue."""
        def op():
            now = datetime.now(timezone.utc).isoformat()
            update_data = {
                "status": status,
                "completed_at": now
            }
            if error_message:
                update_data["error_message"] = str(error_message)[:1000]
            self.client.table("task_queue").update(update_data).eq("task_id", task_id).execute()

        self._call_supabase(op, lambda: None)

    def get_queue_metrics(self) -> Dict[str, Any]:
        """Returns aggregate queue counts by status."""
        def op():
            all_rows = self.client.table("task_queue").select("status").execute().data or []
            counts = {"QUEUED": 0, "CLAIMED": 0, "COMPLETED": 0, "FAILED": 0, "TOTAL": len(all_rows)}
            for r in all_rows:
                s = r.get("status", "QUEUED")
                counts[s] = counts.get(s, 0) + 1
            return counts

        return self._call_supabase(op, lambda: {"QUEUED": 0, "CLAIMED": 0, "COMPLETED": 0, "FAILED": 0, "TOTAL": 0})

    def reclaim_stale_tasks(self, stale_threshold_seconds: int = 900) -> int:
        """
        Visibility timeout recovery: Resets tasks stuck in CLAIMED for longer than threshold
        back to QUEUED (if attempts < max_attempts) or marks FAILED if exhausted.
        """
        def op():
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

        return self._call_supabase(op, lambda: 0)

    # ── Candidate Profile CRUD ──────────────────────────────────────────────

    def get_profile(self) -> list:
        """Returns all profile entries from Supabase; falls back to SQLite."""
        def op():
            res = self.client.table("candidate_profile").select("key, value, description").order("id").execute()
            return [{"label": r["key"], "value": r["value"], "description": r.get("description", "")}
                    for r in (res.data or [])]

        result = self._call_supabase(op, lambda: self.sqlite_fallback.get_profile())
        if not result:
            result = self.sqlite_fallback.get_profile()
        return result

    def save_profile(self, entries: list) -> int:
        """Upserts profile entries to both Supabase and SQLite."""
        now = datetime.now(timezone.utc).isoformat()
        # Always write to SQLite
        count = self.sqlite_fallback.save_profile(entries)

        def op():
            rows = [
                {
                    "key": e.get("label") or e.get("key"),
                    "value": e.get("value", ""),
                    "description": e.get("description", ""),
                    "updated_at": now
                }
                for e in entries if (e.get("label") or e.get("key"))
            ]
            if rows:
                self.client.table("candidate_profile").upsert(rows, on_conflict="key").execute()

        self._call_supabase(op, lambda: None)
        return count

    def get_profile_flat(self) -> dict:
        """Returns a flat {key: value} dict for all profile fields."""
        entries = self.get_profile()
        return {e["label"]: e["value"] for e in entries}

