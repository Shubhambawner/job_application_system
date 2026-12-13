import logging
import queue
import threading
import time
from pathlib import Path
from typing import Dict, Any, Optional

from launch_browser import is_port_open, launch_browser
from .config import config
from .agent_runner import AgentRunner
from .portal_detector import detect_portal
from .profile_loader import load_candidate_profile
from .supabase_db import SupabaseJobDatabase

logger = logging.getLogger(__name__)


class ApplicationTaskQueue:
    """Manages asynchronous background processing for autonomous job application tasks."""

    def __init__(self, workspace_dir: Optional[Path] = None):
        self.workspace_dir = Path(workspace_dir).resolve() if workspace_dir else config.base_dir
        self.db = SupabaseJobDatabase()
        self.runner = AgentRunner(workspace_dir=self.workspace_dir)
        self._queue: queue.Queue = queue.Queue()
        self._active_task: Optional[Dict[str, Any]] = None
        self._lock = threading.Lock()
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True, name="JobAppWorker")
        self._worker_thread.start()

    def enqueue(
        self,
        job_url: str,
        mode: str = "test",
        profile_override: Optional[Dict[str, Any]] = None,
        resume_url: Optional[str] = None,
        model: Optional[str] = None
    ) -> str:
        """Immediately enqueues a job application task and returns its task_id."""
        task_id = f"task_{int(time.time() * 1000)}"
        portal_family = detect_portal(job_url)
        normalized_mode = "real" if mode.lower() == "real" else "test"
        profile = profile_override if profile_override else load_candidate_profile()
        if resume_url:
            profile["resume_url"] = resume_url

        engine = "claude" if (model and model.startswith("claude")) else "agy"
        profile["_model"] = model
        profile["_engine"] = engine

        # Write initial QUEUED state to Supabase tasks table
        self.db.create_task(
            task_id=task_id,
            job_url=job_url,
            portal_family=portal_family,
            mode=normalized_mode,
            status="QUEUED",
            profile_snapshot=profile,
            resume_url=resume_url,
            model=model,
            engine=engine
        )

        # Enqueue into Supabase task_queue table for pull-based workers
        self.db.enqueue_to_queue(
            job_url=job_url,
            mode=normalized_mode,
            resume_url=resume_url or "",
            profile_override=profile,
            task_id=task_id
        )

        # Enqueue for local in-memory execution as well
        self._queue.put({
            "task_id": task_id,
            "job_url": job_url,
            "mode": normalized_mode,
            "profile_override": profile,
            "resume_url": resume_url,
            "model": model
        })
        logger.info("Enqueued task %s for %s (%s mode, model: %s, resume: %s)", task_id, job_url, normalized_mode, model or "adaptive", resume_url or "default")
        return task_id

    def get_active_task(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if self._active_task:
                return dict(self._active_task)
            return None

    def get_queue_size(self) -> int:
        return self._queue.qsize()

    def _worker_loop(self):
        """Sequential background worker that processes jobs one at a time."""
        while True:
            try:
                item = self._queue.get()
                task_id = item["task_id"]
                job_url = item["job_url"]
                mode = item["mode"]
                test_mode = (mode == "test")
                profile_override = item.get("profile_override")

                with self._lock:
                    self._active_task = {
                        "task_id": task_id,
                        "job_url": job_url,
                        "mode": mode,
                        "started_at": time.time(),
                        "running": True
                    }

                # Ensure browser is running on port 9222 (visible headful mode)
                try:
                    if not is_port_open(9222):
                        logger.info("CDP port 9222 not open; auto-launching headful browser...")
                        launch_browser(headless=False, port=9222)
                except Exception as b_err:
                    logger.warning("Failed to auto-launch browser: %s", b_err)

                # Execute application run
                try:
                    task_res = self.runner.run_application(
                        job_url=job_url,
                        profile_override=profile_override,
                        test_mode=test_mode,
                        task_id=task_id,
                        model=item.get("model")
                    )
                    final_status = task_res.get("status", "COMPLETED")
                    if final_status.startswith("BLOCKED_") or final_status in ["FAILED", "ERROR", "TIMEOUT", "INTERRUPTED"]:
                        self.db.complete_queued_task(task_id=task_id, status=final_status, error_message=task_res.get("summary", "")[:500])
                    else:
                        self.db.complete_queued_task(task_id=task_id, status="COMPLETED")
                except Exception as exec_err:
                    logger.error("Error executing task %s: %s", task_id, exec_err, exc_info=True)
                    self.db.update_task_progress(
                        task_id=task_id,
                        status="ERROR",
                        summary=f"Worker exception: {exec_err}"
                    )
                    self.db.complete_queued_task(task_id=task_id, status="FAILED", error_message=str(exec_err))
                finally:
                    with self._lock:
                        self._active_task = None
                    self._queue.task_done()

            except Exception as e:
                logger.error("Unexpected worker loop error: %s", e, exc_info=True)
                time.sleep(1)


# Global singleton instance
task_queue = ApplicationTaskQueue()
