"""
Recruiter Scout Engine for Job Enrichment System.
Discovers relevant HR contacts, Technical Recruiters, and Talent Acquisition Partners
for target companies using web search and LinkedIn public indices.
"""

import re
import logging
import urllib.parse
from typing import List, Dict, Any, Optional
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("RecruiterScout")


class RecruiterScout:
    """Scouts technical recruiters and talent acquisition leads for a company."""

    def __init__(self, timeout: int = 15):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        })

    def scout_company_recruiters(self, company_name: str, max_results: int = 2) -> List[Dict[str, Any]]:
        """
        Searches public web index for recruiters at target company.
        Returns list of contacts with name, headline, linkedin_url.
        """
        if not company_name:
            return []

        query = f'site:linkedin.com/in ("Technical Recruiter" OR "Talent Acquisition" OR "Head of Talent") "{company_name}"'
        search_url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}"

        contacts = []
        try:
            resp = self.session.get(search_url, timeout=self.timeout)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                links = soup.select(".result__url")
                titles = soup.select(".result__title")

                for i, link_elem in enumerate(links[:max_results * 2]):
                    raw_url = link_elem.get_text(strip=True)
                    if "linkedin.com/in/" not in raw_url:
                        continue

                    # Extract actual clean linkedin url
                    match = re.search(r"(https?://(?:www\.)?linkedin\.com/in/[a-zA-Z0-9_-]+)", raw_url)
                    clean_url = match.group(1) if match else f"https://{raw_url}"

                    title_text = titles[i].get_text(strip=True) if i < len(titles) else "Recruiter"
                    
                    # Relevance check: Ensure the search snippet or title mentions key tokens from company name
                    clean_comp = re.sub(r"[^\w\s]", "", company_name).lower()
                    comp_words = [w for w in clean_comp.split() if len(w) > 2 and w not in ("inc", "llc", "ltd", "pvt", "technologies", "solutions", "software", "india")]
                    if comp_words and not any(w in title_text.lower() for w in comp_words):
                        logger.info("Skipping scout link %s: company '%s' not mentioned in search title '%s'", clean_url, company_name, title_text)
                        continue

                    # Duckduckgo titles usually format as: "Name - Title - Company | LinkedIn"
                    name_match = title_text.split("-")[0].strip() if "-" in title_text else title_text.split("|")[0].strip()
                    if len(name_match) > 60 or "..." in name_match:
                        continue

                    contacts.append({
                        "name": name_match,
                        "headline": f"Recruiter at {company_name}",
                        "linkedin_url": clean_url,
                        "source": "public_search_scout"
                    })

                    if len(contacts) >= max_results:
                        break
        except Exception as e:
            logger.warning("Scouting recruiters failed for %s: %s", company_name, e)

        return contacts
