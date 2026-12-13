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


class ScrapeDetailError(Exception):
    """
    Raised by scrape_job_detail() with a specific, user-facing reason instead
    of the caller having to guess why a scrape came back empty (CDP down,
    login/checkpoint wall, navigation timeout, JD selectors didn't match, ...).
    """
    def __init__(self, reason: str, message: str, page_url: Optional[str] = None, page_title: Optional[str] = None):
        self.reason = reason  # short machine-readable code, e.g. "cdp_unreachable"
        self.message = message  # human-readable detail
        self.page_url = page_url
        self.page_title = page_title
        super().__init__(message)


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
        """Closes extra orphan about:blank tabs on the search CDP port to ensure clean, fast attachment."""
        try:
            list_url = f"http://127.0.0.1:{self.cdp_port}/json/list"
            req = urllib.request.Request(list_url)
            with urllib.request.urlopen(req, timeout=3) as resp:
                targets = json.loads(resp.read().decode())
                pages = [t for t in targets if t.get("type") == "page"]
            blank_pages = [p for p in pages if p.get("url") in ("about:blank", "chrome://newtab/", "")]
            for p in blank_pages:
                tid = p.get("id")
                if tid and len(pages) > keep_minimum:
                    try:
                        close_req = urllib.request.Request(f"http://127.0.0.1:{self.cdp_port}/json/close/{tid}", method="PUT")
                        with urllib.request.urlopen(close_req, timeout=2) as _:
                            pass
                        pages = [pg for pg in pages if pg.get("id") != tid]
                    except Exception:
                        pass
        except Exception as e:
            logger.debug("Tab cleanup check skipped: %s", e)

    async def _get_cdp_context(self, playwright_instance) -> BrowserContext:
        """Connects to the persistent Chrome CDP instance, auto-launching if needed."""
        try:
            from job_application_agent.launch_browser import is_port_open, launch_browser
            if not is_port_open(self.cdp_port):
                logger.info("Search CDP port %d not running; auto-launching search browser...", self.cdp_port)
                launch_browser(role="search", port=self.cdp_port, headless=False)
                for _ in range(25):
                    if is_port_open(self.cdp_port):
                        logger.info("Search browser successfully connected on port %d.", self.cdp_port)
                        break
                    await asyncio.sleep(0.4)
        except Exception as e:
            logger.warning("Auto-launch check for search browser failed: %s", e)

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
                try:
                    context = await self._get_cdp_context(p)
                except Exception as e:
                    raise ScrapeDetailError(
                        "cdp_unreachable",
                        f"Could not connect to the Chrome CDP session on port {self.cdp_port} "
                        f"(is the search browser running and logged in?): {e}"
                    )

                page: Page = await context.new_page()

                logger.info("Enriching job %s via %s", job_id, target_url)
                try:
                    await page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
                except Exception as e:
                    page_url = page.url
                    await page.close()
                    raise ScrapeDetailError(
                        "navigation_failed",
                        f"Page navigation to {target_url} failed: {e}",
                        page_url=page_url
                    )

                # Wait for core elements to render
                await asyncio.sleep(random.uniform(2.0, 3.5))
                await page.mouse.wheel(0, 600)
                await asyncio.sleep(random.uniform(1.0, 2.0))

                page_url = page.url
                page_title = await page.title()

                # Detect LinkedIn login/checkpoint/auth-wall pages: these load
                # successfully (no navigation error) but aren't the job page,
                # so the JD selectors will always come back empty.
                if "/checkpoint/" in page_url or "/login" in page_url or "/authwall" in page_url:
                    await page.close()
                    raise ScrapeDetailError(
                        "login_wall",
                        f"LinkedIn redirected to a login/checkpoint page instead of the job "
                        f"posting (session may be logged out or rate-limited): {page_url}",
                        page_url=page_url,
                        page_title=page_title
                    )

                script_content = self._get_detail_script()
                data = await page.evaluate(script_content)

                await page.close()

                if not data:
                    raise ScrapeDetailError(
                        "eval_returned_empty",
                        f"Page script returned no data (unexpected page state at {page_url})",
                        page_url=page_url,
                        page_title=page_title
                    )

                if not data.get("jrd", {}).get("text"):
                    raise ScrapeDetailError(
                        "jd_not_found",
                        f"Job description text was not found on the page (selectors did not "
                        f"match; the job may be closed/removed, or LinkedIn changed its layout). "
                        f"Page title: {page_title!r} at {page_url}",
                        page_url=page_url,
                        page_title=page_title
                    )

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
                    jrd_text=jrd_dict.get("text"),
                    jrd_html=jrd_dict.get("html"),
                    contacts=contacts,
                    similar_jobs=data.get("similarJobs", []),
                    source=self.source_name,
                    extracted_at=data.get("extractedAt")
                )
            except ScrapeDetailError as e:
                logger.error("Scrape failed for job %s [%s]: %s", job_id, e.reason, e.message)
                raise
            except Exception as e:
                logger.error("Unexpected error during scrape_job_detail for job %s: %s", job_id, e)
                raise ScrapeDetailError("unexpected_error", f"Unexpected error: {e}")

    # Backwards-compatible alias for existing callers
    enrich_job_detail = scrape_job_detail
