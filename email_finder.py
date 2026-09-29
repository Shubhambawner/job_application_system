"""
Email Finder Engine for Job Enrichment System.
Implements cascading fallback solutions to resolve recruiter/HR contact emails:
1. Mailmeteor (LinkedIn URL -> Email)
2. AnyMailFinder (LinkedIn -> Email or Name + Company -> Email)
3. GetProspect pattern & domain heuristic fallback

todo: 
adding fallbacks to additional sites:
    https://www.kipplo.com/b2b-data-tools/find-email-from-linkedin/

"""

import re
import logging
import urllib.parse
from typing import Optional, Dict, Any, List
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("EmailFinder")

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")


class EmailFinder:
    """Cascading email discovery system for recruiters and hiring managers."""

    def __init__(self, timeout: int = 15):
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
        Executes cascading fallback to find email.
        Returns dict with email, provider, confidence.
        """
        # 1. Try LinkedIn URL based lookups if available
        if linkedin_url:
            clean_linkedin = linkedin_url.split("?")[0].rstrip("/")
            
            # 1a. Mailmeteor
            email_res = self._lookup_mailmeteor(clean_linkedin)
            if email_res:
                logger.info("Resolved email via Mailmeteor for %s: %s", clean_linkedin, email_res["email"])
                return email_res

            # 1b. AnyMailFinder (LinkedIn mode)
            email_res = self._lookup_anymailfinder_linkedin(clean_linkedin)
            if email_res:
                logger.info("Resolved email via AnyMailFinder (LinkedIn) for %s: %s", clean_linkedin, email_res["email"])
                return email_res

        # 2. Try Name + Company / Domain lookups
        if full_name and (company or domain):
            # 2a. AnyMailFinder (Name + Domain)
            email_res = self._lookup_anymailfinder_name(full_name, company or domain)
            if email_res:
                logger.info("Resolved email via AnyMailFinder (Name) for %s at %s: %s", full_name, company, email_res["email"])
                return email_res

            # 2b. Domain pattern heuristic
            email_res = self._generate_heuristic_email(full_name, company, domain)
            if email_res:
                logger.info("Generated high-probability corporate email pattern for %s at %s: %s", full_name, company, email_res["email"])
                return email_res

        return None

    def _lookup_mailmeteor(self, linkedin_url: str) -> Optional[Dict[str, Any]]:
        """Fetches from Mailmeteor LinkedIn email tool."""
        try:
            target_url = f"https://mailmeteor.com/tools/linkedin-email-finder?linkedin-url={urllib.parse.quote(linkedin_url, safe='')}"
            resp = self.session.get(target_url, timeout=self.timeout)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                # Search for email address in page text or specific result container
                text = soup.get_text()
                emails = EMAIL_REGEX.findall(text)
                # Filter out generic mailmeteor domain emails
                valid = [e for e in emails if "mailmeteor.com" not in e.lower() and "example.com" not in e.lower()]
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
                valid = [e for e in emails if "anymailfinder.com" not in e.lower()]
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
                valid = [e for e in emails if "anymailfinder.com" not in e.lower()]
                if valid:
                    return {
                        "email": valid[0],
                        "source": "anymailfinder_name",
                        "confidence": 0.80
                    }
        except Exception as e:
            logger.debug("AnyMailFinder name exception: %s", e)
        return None

    def _generate_heuristic_email(
        self,
        full_name: str,
        company: Optional[str] = None,
        domain: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Derives standard corporate email pattern when company domain is known or derivable.
        E.g. John Doe at stripe.com -> john.doe@stripe.com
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

        if first and last:
            # Most common corporate pattern: first.last@domain
            candidate_email = f"{first}.{last}@{clean_domain}"
        else:
            candidate_email = f"{first}@{clean_domain}"

        return {
            "email": candidate_email,
            "source": "domain_pattern_heuristic",
            "confidence": 0.65
        }
