import argparse
import logging
import os
import socket
import time
from pathlib import Path
from typing import Dict, Any, Optional
import sys
_src_dir = Path(__file__).resolve().parent
_agent_dir = _src_dir.parent
_root = _agent_dir.parent
for p in [str(_agent_dir), str(_root)]:
    if p not in sys.path:
        sys.path.insert(0, p)

from launch_browser import is_port_open, launch_browser
try:
    from .agent_runner import AgentRunner
    from .supabase_db import SupabaseJobDatabase
except ImportError:
    from src.agent_runner import AgentRunner
    from src.supabase_db import SupabaseJobDatabase
from shared.queue_manager import classify_error
from shared.system_mode import get_global_system_mode

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s")


class CapacityAwareWorker:
    """
    Autonomous pull-based worker that listens to the Supabase task queue.
    Pulls jobs ONLY when the local instance has verified capacity:
    1. Dedicated browser on port 9222 is healthy and open.
    2. No active task is currently being executed.
    3. Cooldown delay has elapsed between consecutive applications.
    """

    def __init__(
        self,
        worker_id: Optional[str] = None,
        port: int = 9222,
        poll_interval_seconds: int = 5,
        cooldown_seconds: int = 5
    ):
        self.worker_id = worker_id or f"worker-{socket.gethostname()}-{os.getpid()}"
        self.port = port
        self.poll_interval = poll_interval_seconds
        self.cooldown_seconds = cooldown_seconds
        self.db = SupabaseJobDatabase()
        self.runner = AgentRunner()
        self.is_running = False
        self.active_task_id: Optional[str] = None

    def check_capacity(self) -> bool:
        """Verifies if this worker can safely accept and process a new browser task."""
        # 1. Verify not currently running a task
        if self.active_task_id is not None:
            return False

        # 2. Verify CDP browser instance is responsive
        if not is_port_open(self.port):
            logger.info("CDP port %d not open; launching headful browser instance...", self.port)
            try:
                launch_browser(headless=False, port=self.port)
                time.sleep(3)
            except Exception as e:
                logger.error("Failed to launch browser on port %d: %s", self.port, e)
                return False

        return True

    def process_task(self, task_record: Dict[str, Any]) -> None:
        """Executes the pulled application task and records output."""
        task_id = task_record.get("task_id")
        job_url = task_record.get("job_url")
        global_mode = get_global_system_mode()
        # If global mode is dev, force test mode (no submission). Otherwise use task's requested mode.
        is_test_mode = (global_mode == "dev") or (task_record.get("mode") == "test")
        effective_mode = "test" if is_test_mode else "real"
        resume_url = task_record.get("resume_url")
        profile_override = task_record.get("profile_override") or {}

        if resume_url:
            profile_override["resume_url"] = resume_url

        self.active_task_id = task_id
        logger.info("⚡ [Worker %s] CLAIMED task %s for: %s (mode: %s [global: %s])", self.worker_id, task_id, job_url, effective_mode, global_mode)

        try:
            res = self.runner.run_application(
                job_url=job_url,
                profile_override=profile_override,
                test_mode=is_test_mode,
                task_id=task_id
            )
            final_status = res.get("status", "COMPLETED")
            self.db.complete_queued_task(task_id=task_id, status=final_status)
            logger.info("✅ [Worker %s] Task %s finished with status: %s", self.worker_id, task_id, final_status)
        except Exception as e:
            logger.error("❌ [Worker %s] Error executing task %s: %s", self.worker_id, task_id, e, exc_info=True)
            is_retryable, category = classify_error(e)
            attempts = task_record.get("attempts", 1)
            max_attempts = task_record.get("max_attempts", 3)
            
            if is_retryable and attempts < max_attempts:
                # Reasonable cause error (transient network, rate limit, timeout): re-queue for retry
                logger.warning("🔄 [Worker %s] Task %s encountered retryable error [%s]. Re-queueing (%d/%d)...", self.worker_id, task_id, category, attempts, max_attempts)
                self.db.client.table("task_queue").update({
                    "status": "QUEUED",
                    "claimed_by": None,
                    "retryable": True,
                    "last_error_category": category,
                    "error_message": f"[{category}] {str(e)[:300]}"
                }).eq("task_id", task_id).execute()
            else:
                # Non-retryable error (expired job, 404, missing profile facts) or exhausted retries
                logger.error("🚫 [Worker %s] Task %s failed permanently [%s]. Not retryable.", self.worker_id, task_id, category)
                self.db.complete_queued_task(task_id=task_id, status="FAILED", error_message=f"[{category}] {str(e)}")
                self.db.client.table("task_queue").update({
                    "retryable": False,
                    "last_error_category": category
                }).eq("task_id", task_id).execute()

            self.db.update_task_progress(
                task_id=task_id,
                status="ERROR",
                duration_seconds=0,
                usage={},
                cost_usd=0,
                summary=f"Worker error [{category}]: {e}"
            )
        finally:
            self.active_task_id = None
            if self.cooldown_seconds > 0:
                logger.info("Resting for %ds cooldown...", self.cooldown_seconds)
                time.sleep(self.cooldown_seconds)

    def run(self) -> None:
        """Main polling loop."""
        self.is_running = True
        logger.info("🚀 [Worker %s] Started capacity-aware queue listener. Polling every %ds...", self.worker_id, self.poll_interval)
        loop_counter = 0

        while self.is_running:
            try:
                loop_counter += 1
                # Check for stale claimed tasks every ~10 minutes
                if loop_counter % 120 == 0:
                    reclaimed = self.db.reclaim_stale_tasks()
                    if reclaimed > 0:
                        logger.info("Reclaimed %d stale claimed tasks back into queue.", reclaimed)

                if self.check_capacity():
                    task = self.db.claim_next_task(self.worker_id)
                    if task:
                        self.process_task(task)
                    else:
                        time.sleep(self.poll_interval)
                else:
                    time.sleep(self.poll_interval)
            except KeyboardInterrupt:
                logger.info("Stopping worker gracefully...")
                self.is_running = False
                break
            except Exception as loop_err:
                logger.warning("Queue poll exception: %s. Retrying in %ds...", loop_err, self.poll_interval)
                time.sleep(self.poll_interval)


def main():
    parser = argparse.ArgumentParser(description="Autonomous Job Application Pull-Based Queue Worker")
    parser.add_argument("--worker-id", type=str, help="Unique identifier for this worker instance")
    parser.add_argument("--port", type=int, default=9222, help="Chrome CDP port (default: 9222)")
    parser.add_argument("--poll-interval", type=int, default=5, help="Poll interval in seconds (default: 5)")
    parser.add_argument("--cooldown", type=int, default=5, help="Cooldown delay between tasks (default: 5)")

    args = parser.parse_args()
    worker = CapacityAwareWorker(
        worker_id=args.worker_id,
        port=args.port,
        poll_interval_seconds=args.poll_interval,
        cooldown_seconds=args.cooldown
    )
    worker.run()


if __name__ == "__main__":
    main()
