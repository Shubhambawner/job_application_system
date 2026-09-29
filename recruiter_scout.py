"""
Recruiter Scout Engine for Job Enrichment System.
Discovers relevant HR contacts, Technical Recruiters, and Talent Acquisition Partners
for target companies using CDP browser search (port 9223) — the same persistent
session used by the job search system, avoiding bot-detection and DDG HTML limitations.
"""

import asyncio
import logging
import os
import re
import urllib.parse
from typing import List, Dict, Any

logger = logging.getLogger("RecruiterScout")

# CDP endpoint for dedicated Recruiter Scout browser (Port 9224)
_CDP_PORT = int(os.environ.get("SCOUT_CDP_PORT", "9224"))
_CDP_ENDPOINT = f"http://127.0.0.1:{_CDP_PORT}"

# Google search query template — site: restricts to LinkedIn profiles
_SEARCH_QUERY_TMPL = (
    'site:linkedin.com/in ("Technical Recruiter" OR "Talent Acquisition" OR '
    '"Head of Talent" OR "HR Manager" OR "People Partner") "{company_name}"'
)


def _is_cdp_available(port: int = _CDP_PORT) -> bool:
    """Quick synchronous check whether the search browser CDP port is open."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


async def _search_via_cdp(company_name: str, max_results: int) -> List[Dict[str, Any]]:
    """
    Opens a Google search in the existing search browser CDP session and
    extracts LinkedIn profile URLs and titles from the result page.
    A new tab is opened, used, then closed — leaving the persistent session untouched.
    """
    from playwright.async_api import async_playwright

    query = _SEARCH_QUERY_TMPL.format(company_name=company_name)
    search_url = f"https://www.google.com/search?q={urllib.parse.quote(query)}&num=10"

    contacts: List[Dict[str, Any]] = []

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(_CDP_ENDPOINT, timeout=20000)
        # Use first existing context (carries logged-in session cookies if any)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = await ctx.new_page()
        try:
            await page.goto(search_url, wait_until="domcontentloaded", timeout=20000)
            # Small wait for JS-rendered results
            await page.wait_for_timeout(1500)

            # Extract all result anchors pointing to linkedin.com/in/
            results = await page.evaluate("""
                () => {
                    const items = [];
                    document.querySelectorAll('a[href]').forEach(a => {
                        const href = a.href || '';
                        if (href.includes('linkedin.com/in/')) {
                            // Clean Google redirect wrappers
                            let clean = href;
                            try {
                                const u = new URL(href);
                                if (u.hostname === 'www.google.com' && u.searchParams.get('q')) {
                                    clean = decodeURIComponent(u.searchParams.get('q'));
                                }
                            } catch(_) {}
                            // Grab the nearest visible text as the title
                            const text = (a.innerText || a.textContent || '').trim();
                            if (clean && !items.find(i => i.url === clean)) {
                                items.push({ url: clean, text: text });
                            }
                        }
                    });
                    return items;
                }
            """)

            clean_comp = re.sub(r"[^\w\s]", "", company_name).lower()
            comp_words = [
                w for w in clean_comp.split()
                if len(w) > 2 and w not in
                ("inc", "llc", "ltd", "pvt", "technologies", "solutions", "software", "india", "gmbh", "corp")
            ]

            # HR/recruiting title keywords — the profile must contain at least one of these
            # to be considered a valid recruiter contact, preventing off-target profiles
            # (engineers, PMs, etc.) from being added even if the company name matches.
            HR_TITLE_KEYWORDS = [
                "recruiter", "recruiting", "talent acquisition", "talent partner",
                "talent lead", "head of talent", "hr manager", "hr business partner",
                "human resources", "people partner", "people operations",
                "staffing", "sourcer", "sourcing", "hiring manager",
                "university recruiter", "campus recruiter", "technical recruiter",
                "hr generalist", "hr director", "chief people",
            ]

            for item in results:
                raw_url: str = item.get("url", "")
                title_text: str = item.get("text", "")

                # Must be a real linkedin.com/in/ profile URL
                match = re.search(r"(https?://(?:www\.)?linkedin\.com/in/[a-zA-Z0-9_%-]+)", raw_url)
                if not match:
                    continue
                clean_url = match.group(1).rstrip("/")

                title_lower = title_text.lower()

                # Gate 1: Company name check — at least one significant company word must appear
                if comp_words and not any(w in title_lower for w in comp_words):
                    logger.debug(
                        "Skipping scout link %s: company '%s' not in title '%s'",
                        clean_url, company_name, title_text
                    )
                    continue

                # Gate 2: HR/recruiting relevance check — profile must look like an HR/recruiting contact
                has_hr_keyword = any(kw in title_lower for kw in HR_TITLE_KEYWORDS)
                if title_text and not has_hr_keyword:
                    logger.debug(
                        "Skipping scout link %s: title '%s' lacks HR/recruiting keywords",
                        clean_url, title_text
                    )
                    continue

                # Parse name from "Name - Title - Company | LinkedIn" format
                name_part = title_text.split("-")[0].strip() if "-" in title_text else title_text.split("|")[0].strip()
                if not name_part or len(name_part) > 60 or "..." in name_part:
                    name_part = clean_url.split("/in/")[-1].replace("-", " ").title()

                contacts.append({
                    "name": name_part,
                    "headline": f"Recruiter at {company_name}",
                    "linkedin_url": clean_url,
                    "source": "cdp_browser_search",
                })

                if len(contacts) >= max_results:
                    break

        except Exception as e:
            logger.warning("CDP search page error for '%s': %s", company_name, e)
            raise
        finally:
            try:
                await page.close()
            except Exception:
                pass

    return contacts


class RecruiterScout:
    """
    Scouts technical recruiters and talent acquisition leads for a company
    using the persistent search browser on CDP port 9223.
    Raises on failure so the caller can mark enrichment as errored (not silently swallowed).
    """

    def __init__(self, timeout: int = 20):
        self.timeout = timeout

    def scout_company_recruiters(self, company_name: str, max_results: int = 2) -> List[Dict[str, Any]]:
        """
        Searches Google (via CDP browser) for LinkedIn recruiter profiles at the target company.

        Returns a list of contacts with name, headline, linkedin_url.
        Raises RuntimeError if CDP is unavailable so service.py can mark it as a real failure.
        """
        if not company_name:
            return []

        if not _is_cdp_available(_CDP_PORT):
            logger.info("Scout CDP port %d not running; auto-launching scout browser...", _CDP_PORT)
            try:
                import time
                from job_application_agent.launch_browser import launch_browser
                launch_browser(role="scout", port=_CDP_PORT, headless=True)
                for _ in range(25):
                    if _is_cdp_available(_CDP_PORT):
                        logger.info("Scout browser successfully connected on port %d.", _CDP_PORT)
                        break
                    time.sleep(0.4)
            except Exception as e:
                logger.warning("Auto-launch for scout browser failed: %s", e)

        if not _is_cdp_available(_CDP_PORT):
            raise RuntimeError(
                f"Scout browser CDP port {_CDP_PORT} is not available. "
                "Ensure the scout browser is running before enrichment."
            )

        logger.info("Scouting recruiters for '%s' via CDP browser search...", company_name)
        try:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None

            if loop and loop.is_running():
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    contacts = pool.submit(asyncio.run, _search_via_cdp(company_name, max_results)).result()
            else:
                contacts = asyncio.run(_search_via_cdp(company_name, max_results))

            logger.info(
                "Scout found %d recruiter(s) for '%s'", len(contacts), company_name
            )
            return contacts
        except Exception as e:
            # Re-raise so service.py treats this as a real failure
            logger.error("Recruiter scout failed for '%s': %s", company_name, e)
            raise RuntimeError(f"Recruiter scout failed for '{company_name}': {e}") from e
