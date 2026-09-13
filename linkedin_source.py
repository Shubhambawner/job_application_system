import asyncio
import json
import logging
import random
import urllib.parse
from pathlib import Path
from typing import List, Dict, Any, Optional

from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from .base_source import BaseJobSource
from .models import (
    CompanyData,
    HiringAgencyData,
    ContactData,
    ScrapedJobSummary,
    ScrapedJobDetail,
)
from .config import config

logger = logging.getLogger(__name__)


class LinkedInJobSource(BaseJobSource):
    """
    Production-grade LinkedIn Job Scraper using Chrome remote CDP on port 9223.
    Reuses persistent human session (.browser_profile_search) to prevent bot detection.
    """

    source_name = "linkedin"

    def __init__(self, cdp_port: Optional[int] = None):
        self.cdp_port = cdp_port or config.search_cdp_port
        self.resources_dir = config.base_dir / "dev_resources" / "linkedin_filter_scraper"

        # Load JS evaluation scripts
        self.index_script_path = self.resources_dir / "scrape_script1.js"
        self.detail_script_path = self.resources_dir / "scrape_script2.js"

    def _get_index_script(self) -> str:
        return self.index_script_path.read_text(encoding="utf-8")

    def _get_detail_script(self) -> str:
        return self.detail_script_path.read_text(encoding="utf-8")

    def _cleanup_stale_tabs(self, keep_minimum: int = 1) -> None:
        """Closes extra orphan tabs on the search CDP port to ensure clean, fast attachment."""
        try:
            list_url = f"http://127.0.0.1:{self.cdp_port}/json/list"
            req = urllib.request.Request(list_url)
            with urllib.request.urlopen(req, timeout=3) as resp:
                targets = json.loads(resp.read().decode())
                pages = [t for t in targets if t.get("type") == "page"]
            if len(pages) > keep_minimum:
                for p in pages[keep_minimum:]:
                    tid = p.get("id")
                    if tid:
                        try:
                            close_req = urllib.request.Request(f"http://127.0.0.1:{self.cdp_port}/json/close/{tid}", method="PUT")
                            with urllib.request.urlopen(close_req, timeout=2) as _:
                                pass
                        except Exception:
                            pass
        except Exception as e:
            logger.debug("Tab cleanup check skipped: %s", e)

    async def _get_cdp_context(self, playwright_instance) -> BrowserContext:
        """Connects to the persistent Chrome CDP instance."""
        self._cleanup_stale_tabs(keep_minimum=1)
        endpoint_url = f"http://127.0.0.1:{self.cdp_port}"
        browser = await playwright_instance.chromium.connect_over_cdp(endpoint_url, timeout=30000)
        contexts = browser.contexts
        if contexts:
            return contexts[0]
        return await browser.new_context()

    async def poll_search_feed(
        self,
        search_query_url: str,
        max_pages: int = 1,
        page_delay_range: tuple = (3.0, 6.0),
        stop_if_all_seen: bool = False,
        is_seen_fn: Optional[Any] = None
    ) -> List[ScrapedJobSummary]:
        """
        Polls LinkedIn search results pages using the Chrome CDP browser.
        Handles pagination (start=0, 25, 50...).
        """
        results: List[ScrapedJobSummary] = []
        parsed = urllib.parse.urlparse(search_query_url)
        qs = urllib.parse.parse_qs(parsed.query)

        start_offset = int(qs.get("start", [0])[0])

        async with async_playwright() as p:
            try:
                context = await self._get_cdp_context(p)
                page: Page = await context.new_page()

                for page_idx in range(max_pages):
                    current_start = start_offset + (page_idx * 25)
                    qs["start"] = [str(current_start)]
                    page_url = urllib.parse.urlunparse((
                        parsed.scheme,
                        parsed.netloc,
                        parsed.path,
                        parsed.params,
                        urllib.parse.urlencode(qs, doseq=True),
                        parsed.fragment
                    ))

                    logger.info("Scraping LinkedIn search feed page %d: %s", page_idx + 1, page_url)
                    await page.goto(page_url, wait_until="domcontentloaded", timeout=45000)

                    # Human-like scroll down to trigger lazy loading of cards
                    for _ in range(3):
                        await page.mouse.wheel(0, 800)
                        await asyncio.sleep(random.uniform(0.8, 1.6))

                    await asyncio.sleep(random.uniform(2.0, 3.5))

                    # Evaluate stage 1 script in browser context
                    script_content = self._get_index_script()
                    raw_jobs = await page.evaluate(script_content)

                    if not raw_jobs:
                        logger.warning("No job cards found on page %d", page_idx + 1)
                        break

                    logger.info("Found %d cards on page %d", len(raw_jobs), page_idx + 1)
                    page_new_count = 0
                    for item in raw_jobs:
                        jid = str(item.get("jobId"))
                        if is_seen_fn and is_seen_fn(self.source_name, jid):
                            pass
                        else:
                            page_new_count += 1

                        summary = ScrapedJobSummary(
                            job_id=jid,
                            title=item.get("title") or "Unknown Title",
                            company_name=item.get("company") or "Unknown Company",
                            location=item.get("location"),
                            posted_relative=item.get("posted"),
                            easy_apply=bool(item.get("easyApply")),
                            verified=bool(item.get("verified")),
                            logo_url=item.get("logo"),
                            raw_data=item
                        )
                        results.append(summary)

                    if stop_if_all_seen and is_seen_fn and page_new_count == 0 and len(raw_jobs) > 0:
                        logger.info("All %d jobs on page %d are already indexed. Stopping pagination early.", len(raw_jobs), page_idx + 1)
                        break

                    if page_idx < max_pages - 1:
                        delay = random.uniform(*page_delay_range)
                        logger.info("Waiting %.1fs before next page...", delay)
                        await asyncio.sleep(delay)

                await page.close()
            except Exception as e:
                logger.error("Error during LinkedIn poll_search_feed: %s", e)
                raise e

        return results

    async def scrape_job_detail(
        self,
        job_id: str,
        job_url: Optional[str] = None
    ) -> Optional[ScrapedJobDetail]:
        """
        Scrapes full job details (JD text, company info, workplace type, apply URLs)
        by visiting the job view page and evaluating scrape_script2.js.
        """
        target_url = job_url or f"https://www.linkedin.com/jobs/view/{job_id}/"

        async with async_playwright() as p:
            try:
                context = await self._get_cdp_context(p)
                page: Page = await context.new_page()

                logger.info("Enriching job %s via %s", job_id, target_url)
                await page.goto(target_url, wait_until="domcontentloaded", timeout=45000)

                # Wait for core elements to render
                await asyncio.sleep(random.uniform(2.0, 3.5))
                await page.mouse.wheel(0, 600)
                await asyncio.sleep(random.uniform(1.0, 2.0))

                script_content = self._get_detail_script()
                data = await page.evaluate(script_content)

                await page.close()

                if not data:
                    logger.error("Failed to extract data for job %s", job_id)
                    return None

                # Process parsed data into models
                comp_dict = data.get("company", {})
                company = CompanyData(
                    name=comp_dict.get("name") or "Unknown Company",
                    url=comp_dict.get("url"),
                    logo_url=comp_dict.get("logo")
                )

                # Contacts & Agencies
                contacts: List[ContactData] = []
                agency: Optional[HiringAgencyData] = None

                for c in data.get("contacts", []):
                    profile_url = c.get("profileUrl")
                    if not profile_url or "/in/" not in profile_url:
                        continue

                    is_agency = c.get("isAgencyHeuristic", False)
                    c_type = "agency_recruiter" if is_agency else "in_house_hr"

                    if is_agency and c.get("agencyNameGuess") and not agency:
                        agency = HiringAgencyData(name=c["agencyNameGuess"])

                    contacts.append(ContactData(
                        name=c.get("name") or "Recruiter",
                        linkedin_url=profile_url,
                        headline=c.get("headline"),
                        avatar_url=c.get("avatarUrl"),
                        contact_type=c_type,
                        company_name=company.name if not is_agency else None,
                        agency_name=agency.name if agency else None,
                        role_in_job=c.get("roleInJob", "job_poster")
                    ))

                app_dict = data.get("application", {})
                jrd_dict = data.get("jrd", {})

                return ScrapedJobDetail(
                    job_id=str(data.get("jobId") or job_id),
                    title=data.get("title") or "Unknown Title",
                    company=company,
                    agency=agency,
                    location=data.get("location"),
                    workplace_type=data.get("workplaceType", "Unknown"),
                    employment_type=data.get("employmentType"),
                    posted_time_raw=data.get("postedTime"),
                    applicant_count=data.get("applicantCount"),
                    easy_apply=bool(app_dict.get("easyApply")),
                    apply_url=app_dict.get("cleanApplyUrl") or target_url,
                    raw_apply_url=app_dict.get("rawApplyUrl"),
                    jrd_text=jrd_dict.get("text"),
                    contacts=contacts,
                    similar_jobs=data.get("similarJobs", []),
                    source=self.source_name,
                    extracted_at=data.get("extractedAt")
                )
            except Exception as e:
                logger.error("Error during scrape_job_detail for job %s: %s", job_id, e)
                return None

    # Backwards-compatible alias for existing callers
    enrich_job_detail = scrape_job_detail
