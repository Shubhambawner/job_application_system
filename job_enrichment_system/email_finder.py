"""
Email Finder Engine for Job Enrichment System.
Implements cascading fallback solutions to resolve recruiter/HR contact emails:
1. LinkedIn Authenticated Browser Session (Direct Profile & Contact Info Inspection)
2. Mailmeteor (LinkedIn URL -> Email)
3. AnyMailFinder (LinkedIn URL -> Email or Name + Company -> Email)
4. GetProspect (Name + Company / Domain -> Email)
5. Domain Pattern Heuristics & Corporate Email Candidate Generation
"""

import argparse
import asyncio
import json
import logging
import os
import re
import urllib.parse
import urllib.request
from typing import Optional, Dict, Any, List

import requests
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

logger = logging.getLogger("EmailFinder")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")

DUMMY_DOMAINS = {"anymailfinder.com", "mailmeteor.com", "getprospect.com", "example.com", "acme.com", "domain.com"}
INVALID_EXTS = {".js", ".css", ".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp"}
SOCIAL_DOMAINS = {"linkedin.com", "github.com", "twitter.com", "x.com", "medium.com", "facebook.com", "instagram.com"}


def is_valid_discovered_email(email: str) -> bool:
    if not email or "@" not in email:
        return False
    parts = email.lower().split("@")
    if len(parts) != 2:
        return False
    domain = parts[1]
    if domain in DUMMY_DOMAINS:
        return False
    for d in DUMMY_DOMAINS:
        if domain.endswith("." + d):
            return False
    for ext in INVALID_EXTS:
        if email.lower().endswith(ext):
            return False
    return True


def _ensure_browser_running(port: int = 9223) -> bool:
    """Checks whether the persistent browser CDP port is open; auto-launches if closed."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1) as resp:
            if resp.status == 200:
                return True
    except Exception:
        pass

    logger.info("Browser CDP port %d not running; auto-launching persistent browser session...", port)
    try:
        import time
        from job_application_agent.launch_browser import launch_browser
        launch_browser(role="search", port=port, headless=True)
        for _ in range(25):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1) as resp:
                    if resp.status == 200:
                        logger.info("Browser successfully connected on CDP port %d.", port)
                        return True
            except Exception:
                pass
            time.sleep(0.4)
    except Exception as e:
        logger.warning("Auto-launch for browser on port %d failed: %s", port, e)

    return False


class EmailFinder:
    """Cascading email discovery system for recruiters and hiring managers."""

    def __init__(self, timeout: int = 20):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        })

    def find_email(
        self,
        linkedin_url: Optional[str] = None,
        full_name: Optional[str] = None,
        company: Optional[str] = None,
        domain: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Executes cascading fallback to find email:
        1. LinkedIn Authenticated Browser Session (direct profile & contact info)
        2. Mailmeteor (LinkedIn URL -> Email)
        3. AnyMailFinder (LinkedIn URL -> Email)
        4. AnyMailFinder (Name + Company/Domain -> Email)
        5. GetProspect (Name + Company/Domain -> Email)
        6. Domain Pattern Heuristics (Corporate Candidate Generation)
        """
        logger.info("Starting email discovery (URL: %s, Name: %s, Company: %s, Domain: %s)", linkedin_url, full_name, company, domain)

        # 1. Try LinkedIn URL inspection via authenticated browser session
        if linkedin_url:
            clean_linkedin = linkedin_url.split("?")[0].rstrip("/")
            logger.info("Checking LinkedIn profile via authenticated CDP session for: %s", clean_linkedin)
            
            cdp_res = self._lookup_linkedin_cdp(clean_linkedin)
            if cdp_res and cdp_res.get("email"):
                logger.info("Direct email resolved via LinkedIn profile for %s: %s (source: %s)", clean_linkedin, cdp_res["email"], cdp_res.get("source"))
                return cdp_res

            # Update extracted metadata if profile inspection revealed them
            if cdp_res:
                if not full_name and cdp_res.get("full_name"):
                    full_name = cdp_res["full_name"]
                    logger.info("Discovered full name from profile: %s", full_name)
                if not company and cdp_res.get("company"):
                    company = cdp_res["company"]
                    logger.info("Discovered company from profile: %s", company)
                if not domain and cdp_res.get("domain"):
                    domain = cdp_res["domain"]
                    logger.info("Discovered domain from profile: %s", domain)

            # 1b. Fallback to Mailmeteor tool
            logger.info("Attempting Mailmeteor fallback lookup for: %s", clean_linkedin)
            email_res = self._lookup_mailmeteor(clean_linkedin)
            if email_res:
                logger.info("Resolved email via Mailmeteor for %s: %s", clean_linkedin, email_res["email"])
                return email_res

            # 1c. Fallback to AnyMailFinder (LinkedIn mode)
            logger.info("Attempting AnyMailFinder (LinkedIn) fallback lookup for: %s", clean_linkedin)
            email_res = self._lookup_anymailfinder_linkedin(clean_linkedin)
            if email_res:
                logger.info("Resolved email via AnyMailFinder (LinkedIn) for %s: %s", clean_linkedin, email_res["email"])
                return email_res

        # 2. Try Name + Company / Domain lookups across the core finding tools
        if full_name and (company or domain):
            # 2a. AnyMailFinder (Name + Domain/Company)
            logger.info("Attempting AnyMailFinder (Name+Company) lookup for %s at %s...", full_name, company or domain)
            email_res = self._lookup_anymailfinder_name(full_name, company or domain)
            if email_res:
                logger.info("Resolved email via AnyMailFinder (Name) for %s at %s: %s", full_name, company, email_res["email"])
                return email_res

            # 2b. GetProspect (Name + Company/Domain)
            logger.info("Attempting GetProspect lookup for %s at %s...", full_name, company or domain)
            email_res = self._lookup_getprospect(full_name, company or domain, domain)
            if email_res:
                logger.info("Resolved email via GetProspect for %s at %s: %s", full_name, company, email_res["email"])
                return email_res

            # 2c. Domain pattern heuristic fallback
            logger.info("Evaluating domain pattern heuristics for %s at %s (domain: %s)...", full_name, company, domain)
            email_res = self._generate_heuristic_email(full_name, company, domain)
            if email_res:
                logger.info("Generated corporate email pattern for %s at %s: %s (confidence: %.2f)", full_name, company, email_res["email"], email_res["confidence"])
                return email_res

        logger.warning("Email discovery completed with no verified or heuristic email resolved.")
        return None

    def _lookup_linkedin_cdp(self, linkedin_url: str) -> Optional[Dict[str, Any]]:
        """Inspects profile via logged-in LinkedIn CDP browser session on port 9223 or 9224."""
        port = 9223
        if not _ensure_browser_running(port):
            port = 9224
            if not _ensure_browser_running(port):
                logger.error("No CDP browser session available on port 9223 or 9224.")
                return None

        async def _scrape():
            async with async_playwright() as p:
                browser = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
                page = await ctx.new_page()
                try:
                    logger.info("Navigating to profile: %s", linkedin_url)
                    await page.goto(linkedin_url, wait_until="domcontentloaded", timeout=25000)
                    await page.wait_for_timeout(3000)

                    # Extract page text lines to avoid brittle CSS class obfuscation
                    main_elem = await page.query_selector("main") or await page.query_selector("body")
                    main_text = await main_elem.inner_text() if main_elem else ""
                    lines = [l.strip() for l in main_text.split("\n") if l.strip()]

                    # 1. Full Name
                    name = ""
                    title = await page.title()
                    if "|" in title:
                        name = title.split("|")[0].strip()

                    # 2. Headline & Top-Card Details
                    headline = ""
                    name_idx = -1
                    if name:
                        for i, l in enumerate(lines[:12]):
                            if name.lower() in l.lower() or l.lower() in name.lower():
                                name_idx = i
                                break

                    if name_idx >= 0 and name_idx + 1 < len(lines):
                        for l in lines[name_idx + 1:name_idx + 6]:
                            if l in ("· 1st", "· 2nd", "· 3rd", "· 3rd+", "He/Him", "She/Her", "They/Them"):
                                continue
                            headline = l
                            break

                    logger.info("Extracted basic info: Name='%s', Headline='%s'", name, headline)

                    # 3. Dynamic Company Discovery (Primary: Headline & Top Card Proximity)
                    company = ""
                    domain = ""

                    # 3a. Parse company from headline (e.g. "Engineering Manager at Google", "Recruiter @ Amazon")
                    if headline:
                        hl_match = re.search(r'(?:at|@)\s+([A-Za-z0-9&.,\s\-]+?)(?:\s*[|•,\(\/]|\s*$)', headline, re.IGNORECASE)
                        if hl_match:
                            candidate_comp = hl_match.group(1).strip()
                            if candidate_comp and len(candidate_comp) < 50:
                                company = candidate_comp
                                logger.info("Identified current company from headline: %s", company)

                    # 3b. Verify against Contact Info proximity in top-card lines
                    if not company:
                        try:
                            ci_idx = lines.index("Contact info")
                            if ci_idx + 1 < len(lines):
                                candidate_comp = lines[ci_idx + 1]
                                if not re.search(r'connection|follower|message|connect', candidate_comp, re.IGNORECASE):
                                    company = candidate_comp
                                    logger.info("Identified current company from top-card: %s", company)
                        except ValueError:
                            pass

                    # 4. Resolve Domain from Company
                    KNOWN_DOMAINS = {
                        "google": "google.com",
                        "google cloud": "google.com",
                        "randstad": "randstadsourceright.com",
                        "randstad sourceright": "randstadsourceright.com",
                        "korn ferry": "kornferry.com",
                        "microsoft": "microsoft.com",
                        "amazon": "amazon.com",
                        "meta": "meta.com",
                        "apple": "apple.com",
                        "nvidia": "nvidia.com",
                        "cred": "cred.club",
                        "flipkart": "flipkart.com",
                        "phonepe": "phonepe.com",
                        "swiggy": "swiggy.in",
                        "zomato": "zomato.com",
                        "uber": "uber.com",
                    }

                    comp_lower = company.lower()
                    for k, d in KNOWN_DOMAINS.items():
                        if k == comp_lower or comp_lower.startswith(k + " "):
                            domain = d
                            break

                    if not domain and company:
                        clean_c = re.sub(r"[^\w]", "", company).lower()
                        for suf in ("inc", "llc", "pvt", "ltd", "technologies", "solutions", "corp", "corporation"):
                            if clean_c.endswith(suf):
                                clean_c = clean_c[:-len(suf)]
                        if clean_c:
                            domain = f"{clean_c}.com"

                    logger.info("Resolved corporate identity: Company='%s', Domain='%s'", company, domain)

                    # 5. Check Contact Info Modal for explicitly exposed email
                    found_emails = []
                    link = page.get_by_role("link", name=re.compile(r"Contact info", re.I))
                    if await link.count() > 0:
                        logger.info("Opening Contact info modal...")
                        await link.first.scroll_into_view_if_needed()
                        await link.first.click(force=True)
                        await page.wait_for_timeout(2500)

                        modals = await page.query_selector_all("div[role='dialog'], .artdeco-modal")
                        for m in modals:
                            t = await m.inner_text()
                            for e in EMAIL_REGEX.findall(t):
                                if is_valid_discovered_email(e) and "linkedin" not in e.lower():
                                    found_emails.append(e)

                    # 6. Check Profile Page Text fallback (e.g. About / Summary)
                    if not found_emails:
                        for e in EMAIL_REGEX.findall(main_text):
                            if is_valid_discovered_email(e) and "linkedin" not in e.lower():
                                found_emails.append(e)

                    res = {
                        "full_name": name,
                        "headline": headline,
                        "company": company,
                        "domain": domain,
                    }

                    if found_emails:
                        res["email"] = found_emails[0]
                        res["all_found_emails"] = list(set(found_emails))
                        res["source"] = "linkedin_profile_contact_info"
                        res["confidence"] = 0.95
                        logger.info("Found verified email(s) on profile: %s", found_emails)

                    return res

                finally:
                    await page.close()

        try:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None

            if loop and loop.is_running():
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    return pool.submit(asyncio.run, _scrape()).result()
            else:
                return asyncio.run(_scrape())
        except Exception as e:
            logger.error("LinkedIn CDP lookup exception: %s", e)
            return None

    def _lookup_mailmeteor(self, linkedin_url: str) -> Optional[Dict[str, Any]]:
        """Fetches from Mailmeteor LinkedIn email tool."""
        try:
            target_url = f"https://mailmeteor.com/tools/linkedin-email-finder?linkedin-url={urllib.parse.quote(linkedin_url, safe='')}"
            resp = self.session.get(target_url, timeout=self.timeout)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                text = soup.get_text()
                emails = EMAIL_REGEX.findall(text)
                valid = [e for e in emails if is_valid_discovered_email(e)]
                if valid:
                    return {
                        "email": valid[0],
                        "source": "mailmeteor",
                        "confidence": 0.85
                    }
        except Exception as e:
            logger.debug("Mailmeteor lookup exception: %s", e)
        return None

    def _lookup_anymailfinder_linkedin(self, linkedin_url: str) -> Optional[Dict[str, Any]]:
        """Fetches from AnyMailFinder from-linkedin tool."""
        try:
            endpoint = "https://anymailfinder.com/email-finder/from-linkedin"
            resp = self.session.post(
                endpoint,
                data={"linkedin_url": linkedin_url},
                headers={"Referer": "https://anymailfinder.com/email-finder/from-linkedin"},
                timeout=self.timeout
            )
            if resp.status_code == 200:
                emails = EMAIL_REGEX.findall(resp.text)
                valid = [e for e in emails if is_valid_discovered_email(e)]
                if valid:
                    return {
                        "email": valid[0],
                        "source": "anymailfinder_linkedin",
                        "confidence": 0.85
                    }
        except Exception as e:
            logger.debug("AnyMailFinder linkedin exception: %s", e)
        return None

    def _lookup_anymailfinder_name(self, full_name: str, company: str) -> Optional[Dict[str, Any]]:
        """Fetches from AnyMailFinder standard email finder."""
        try:
            endpoint = "https://anymailfinder.com/email-finder"
            resp = self.session.post(
                endpoint,
                data={"name": full_name, "company": company},
                headers={"Referer": "https://anymailfinder.com/email-finder"},
                timeout=self.timeout
            )
            if resp.status_code == 200:
                emails = EMAIL_REGEX.findall(resp.text)
                valid = [e for e in emails if is_valid_discovered_email(e)]
                if valid:
                    return {
                        "email": valid[0],
                        "source": "anymailfinder_name",
                        "confidence": 0.80
                    }
        except Exception as e:
            logger.debug("AnyMailFinder name exception: %s", e)
        return None

    def _lookup_getprospect(self, full_name: str, company: str, domain: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Fetches from GetProspect name + company/domain search tool."""
        try:
            target_company = domain or company
            endpoint = "https://getprospect.com/email-finder"
            resp = self.session.post(
                endpoint,
                data={"name": full_name, "company": target_company},
                headers={
                    "Referer": "https://getprospect.com/email-finder",
                    "Origin": "https://getprospect.com"
                },
                timeout=self.timeout
            )
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                text = soup.get_text()
                emails = EMAIL_REGEX.findall(text)
                valid = [e for e in emails if is_valid_discovered_email(e) and "getprospect.com" not in e.lower()]
                if valid:
                    return {
                        "email": valid[0],
                        "source": "getprospect",
                        "confidence": 0.85
                    }
        except Exception as e:
            logger.debug("GetProspect lookup exception: %s", e)
        return None

    def _generate_heuristic_email(
        self,
        full_name: str,
        company: Optional[str] = None,
        domain: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Derives standard corporate email patterns when company domain is known or derivable.
        E.g. Rajith Noojibail at google.com -> rajith.noojibail@google.com, rnoojibail@google.com
        """
        parts = [p.strip().lower() for p in full_name.strip().split() if p.strip()]
        if not parts:
            return None

        # Resolve domain
        clean_domain = domain
        if not clean_domain and company:
            clean_company = re.sub(r"[^a-zA-Z0-9]", "", company).lower()
            clean_domain = f"{clean_company}.com"

        if not clean_domain or "." not in clean_domain:
            return None

        first = parts[0]
        last = parts[-1] if len(parts) > 1 else ""

        candidate_patterns = []
        if first and last:
            candidate_patterns.append(f"{first}.{last}@{clean_domain}")
            candidate_patterns.append(f"{first[0]}{last}@{clean_domain}")
            candidate_patterns.append(f"{first}{last}@{clean_domain}")
            candidate_patterns.append(f"{first}@{clean_domain}")
        else:
            candidate_patterns.append(f"{first}@{clean_domain}")

        return {
            "email": candidate_patterns[0],
            "alternate_emails": candidate_patterns[1:] if len(candidate_patterns) > 1 else [],
            "source": "domain_pattern_heuristic",
            "confidence": 0.70,
            "full_name": full_name,
            "company": company,
            "domain": clean_domain
        }


def main():
    parser = argparse.ArgumentParser(description="Autonomous Email Finder Tool")
    parser.add_argument("--url", "--linkedin-url", dest="linkedin_url", help="LinkedIn profile URL to resolve email for")
    parser.add_argument("--name", help="Full name of target contact (optional)")
    parser.add_argument("--company", help="Target company name (optional)")
    parser.add_argument("--domain", help="Target company domain (optional)")
    args = parser.parse_args()

    finder = EmailFinder()
    result = finder.find_email(
        linkedin_url=args.linkedin_url,
        full_name=args.name,
        company=args.company,
        domain=args.domain
    )

    print("\n" + "=" * 50)
    print("EMAIL FINDER RESULT:")
    print("=" * 50)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
