"""
Continuous Polling Scheduler for Job Search System.
Monitors registered search queries, paginates results, and orchestrates periodic
scraping passes with human-like jitter and early-exit deduplication.
"""

import argparse
import asyncio
import logging
import signal
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .service import JobSearchService
from .config import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("JobSearchScheduler")


class JobSearchScheduler:
    """
    Manages continuous polling schedules across multiple job sources and filter URLs.
    Respects per-filter poll_interval_minutes, max_pages pagination limits, and rate limits.
    """

    def __init__(self):
        self.service = JobSearchService()
        self.running = False

    def _should_poll(self, cfg: dict) -> bool:
        """Determines if enough time has passed since last_polled_at."""
        if not cfg.get("enabled", True):
            return False

        last_polled_str = cfg.get("last_polled_at")
        if not last_polled_str:
            return True

        try:
            # Parse ISO timestamp
            last_polled = datetime.fromisoformat(last_polled_str.replace("Z", "+00:00"))
            if last_polled.tzinfo is None:
                last_polled = last_polled.replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            elapsed_minutes = (now - last_polled).total_seconds() / 60.0
            interval = cfg.get("poll_interval_minutes", 120)
            return elapsed_minutes >= interval
        except Exception as e:
            logger.warning("Error checking poll time for config %s: %s. Re-polling.", cfg.get("id"), e)
            return True

    async def run_single_pass(self, sync_supabase: bool = True):
        """Executes one polling pass over all configs ready for polling."""
        configs = self.service.repo.get_search_configs()
        if not configs:
            logger.warning("No search configs found in search_configs.json.")
            return

        logger.info("Scheduler pass: evaluating %d configured search filter(s)...", len(configs))
        for cfg in configs:
            if not self._should_poll(cfg):
                logger.info("Config '%s' is not due yet (interval=%dm). Skipping.", cfg.get("name"), cfg.get("poll_interval_minutes", 120))
                continue

            cfg_id = cfg.get("id")
            logger.info(">>> Polling trigger: %s (%s)", cfg.get("name"), cfg_id)
            try:
                stats = await self.service.run_search_poll(
                    search_query_url=cfg.get("search_url"),
                    source_name=cfg.get("source", "linkedin"),
                    max_pages=cfg.get("max_pages", 2),
                    auto_enrich=cfg.get("auto_enrich", True),
                    max_enrich_jobs=cfg.get("max_enrich_per_run", 5),
                    stop_if_all_seen=True,
                    config_id=cfg_id
                )
                logger.info("Poll result for %s: %s", cfg_id, stats)

                if sync_supabase:
                    sync_stats = self.service.repo.sync_all_to_supabase()
                    logger.info("Supabase sync stats: %s", sync_stats)
            except Exception as e:
                logger.error("Error polling config %s: %s", cfg_id, e)

            # Jitter between different search queries
            await asyncio.sleep(5.0)

    async def start_daemon(self, check_interval_seconds: int = 60, sync_supabase: bool = True):
        """Runs continuous polling loop daemon."""
        self.running = True
        logger.info("Starting Job Search Scheduler daemon (check_interval=%ds)...", check_interval_seconds)

        def _handle_exit():
            logger.info("Shutdown signal received. Stopping scheduler...")
            self.running = False

        loop = asyncio.get_running_loop()
        try:
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(sig, _handle_exit)
        except (NotImplementedError, AttributeError):
            # Windows signal handler fallback
            pass

        while self.running:
            try:
                await self.run_single_pass(sync_supabase=sync_supabase)
            except Exception as e:
                logger.error("Error in scheduler loop: %s", e)

            # Sleep between schedule evaluations
            for _ in range(check_interval_seconds):
                if not self.running:
                    break
                await asyncio.sleep(1.0)

        logger.info("Job Search Scheduler daemon stopped.")


def main():
    parser = argparse.ArgumentParser(description="Job Search System Polling Scheduler")
    parser.add_argument("--run-once", action="store_true", help="Run one pass for all ready configs and exit")
    parser.add_argument("--check-interval", type=int, default=120, help="Check interval in seconds for daemon mode (default: 120s)")
    parser.add_argument("--no-supabase", action="store_true", help="Disable Supabase sync")
    args = parser.parse_args()

    scheduler = JobSearchScheduler()
    if args.run_once:
        asyncio.run(scheduler.run_single_pass(sync_supabase=not args.no_supabase))
    else:
        try:
            asyncio.run(scheduler.start_daemon(
                check_interval_seconds=args.check_interval,
                sync_supabase=not args.no_supabase
            ))
        except KeyboardInterrupt:
            logger.info("Scheduler interrupted by user.")


if __name__ == "__main__":
    main()
