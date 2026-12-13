import asyncio
import logging
from typing import Optional, Dict, Any, List
from .linkedin_source import LinkedInJobSource, ScrapeDetailError
from .repository import JobRepository
from .models import ScrapedJobSummary
from .config import config

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("JobSearchService")


class JobSearchService:
    """
    Main orchestration service for the Job Search System.
    Coordinates polling, enrichment, deduplication, and persistence.
    """

    def __init__(self):
        self.repo = JobRepository()
        self.sources = {
            "linkedin": LinkedInJobSource()
        }

    async def run_search_poll(
        self,
        search_query_url: str,
        source_name: str = "linkedin",
        max_pages: int = 1,
        auto_enrich: bool = True,
        max_enrich_jobs: Optional[int] = None,
        stop_if_all_seen: bool = True,
        config_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes a complete poll pass:
        1. Scrapes Stage 1 cards with multi-page pagination and duplicate checking.
        2. Upserts summaries to repository.
        3. Enriches details (Stage 2) for newly indexed jobs.
        """
        source = self.sources.get(source_name)
        if not source:
            raise ValueError(f"Unknown source: {source_name}")

        logger.info("Starting search poll for source: %s (max_pages=%d)", source_name, max_pages)
        summaries = await source.poll_search_feed(
            search_query_url,
            max_pages=max_pages,
            stop_if_all_seen=stop_if_all_seen,
            is_seen_fn=self.repo.has_job
        )
        logger.info("Fetched %d job cards from %s", len(summaries), source_name)

        new_jobs = []
        for s in summaries:
            is_new = not self.repo.has_job(source_name, s.job_id)
            self.repo.save_job_summary(s, source=source_name)
            if is_new:
                new_jobs.append(s)

        logger.info("Indexed %d total jobs (%d brand new) for %s", len(summaries), len(new_jobs), source_name)

        # Update source state
        self.repo.update_source_state(source_name, {
            "last_polled_at": summaries[0].raw_data.get("extractedAt") if summaries else None,
            "total_seen_in_batch": len(summaries),
            "new_jobs_in_batch": len(new_jobs)
        })

        if config_id:
            self.repo.update_search_config_poll_time(config_id, len(new_jobs))

        scraped_details_count = 0
        should_scrape_details = auto_enrich if auto_enrich is not None else True
        if should_scrape_details:
            # Scrape full details (JD text, apply links) for all newly found jobs (or up to detail_limit)
            detail_limit = max_enrich_jobs if max_enrich_jobs is not None else max(len(new_jobs), 25)
            jobs_to_scrape = list(new_jobs)
            if len(jobs_to_scrape) < detail_limit:
                unprocessed = self.repo.list_unprocessed_jobs(limit=detail_limit - len(jobs_to_scrape))
                for up in unprocessed:
                    jid = up.get("source_job_id")
                    if not any(j.job_id == jid for j in jobs_to_scrape):
                        jobs_to_scrape.append(ScrapedJobSummary(
                            job_id=jid,
                            title=up.get("title", ""),
                            company_name=up.get("company_name", ""),
                            location=up.get("location"),
                            posted_relative=up.get("posted_time_raw"),
                            easy_apply=up.get("apply_type") == "easy_apply",
                            verified=False,
                            logo_url=up.get("logo_url"),
                            raw_data=up
                        ))

            if jobs_to_scrape:
                target_batch = jobs_to_scrape[:detail_limit]
                logger.info("Scraping full JD details for %d jobs...", len(target_batch))
                for idx, summary in enumerate(target_batch):
                    logger.info("[%d/%d] Scraping details for job: %s (%s)", idx + 1, len(target_batch), summary.title, summary.company_name)
                    try:
                        detail = await source.scrape_job_detail(summary.job_id)
                        self.repo.save_job_detail(detail)
                        scraped_details_count += 1
                    except ScrapeDetailError as e:
                        logger.warning("Skipping job %s: [%s] %s", summary.job_id, e.reason, e.message)
                    await asyncio.sleep(2.0)

        result_stats = {
            "source": source_name,
            "total_cards": len(summaries),
            "new_jobs": len(new_jobs),
            "scraped_details": scraped_details_count,
            "enriched_jobs": scraped_details_count  # Backwards compatibility key
        }
        logger.info("Poll run complete: %s", result_stats)
        return result_stats

    async def run_all_configured_polls(self) -> List[Dict[str, Any]]:
        """Runs polling for all enabled search filters in search_configs.json."""
        configs = self.repo.get_search_configs()
        results = []
        for cfg in configs:
            if not cfg.get("enabled", True):
                continue
            logger.info("Running configured poll: %s (%s)", cfg.get("name"), cfg.get("id"))
            try:
                stats = await self.run_search_poll(
                    search_query_url=cfg.get("search_url"),
                    source_name=cfg.get("source", "linkedin"),
                    max_pages=cfg.get("max_pages", 2),
                    auto_enrich=cfg.get("auto_enrich", True),
                    max_enrich_jobs=cfg.get("max_enrich_per_run", 5),
                    config_id=cfg.get("id")
                )
                results.append({"config_id": cfg.get("id"), "status": "success", "stats": stats})
            except Exception as e:
                logger.error("Failed poll for config %s: %s", cfg.get("id"), e)
                results.append({"config_id": cfg.get("id"), "status": "error", "error": str(e)})

            await asyncio.sleep(5.0)
        return results


if __name__ == "__main__":
    import sys
    test_inputs_file = config.base_dir / "dev_resources" / "test_inputs"
    search_url = test_inputs_file.read_text(encoding="utf-8").strip() if test_inputs_file.exists() else None

    if not search_url:
        print("Please provide a search URL in dev_resources/test_inputs")
        sys.exit(1)

    svc = JobSearchService()
    asyncio.run(svc.run_search_poll(search_url, max_pages=1, auto_enrich=True, max_enrich_jobs=2))
