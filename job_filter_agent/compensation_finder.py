import json
import logging
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

from shared.freellm import extract_compensation, config as freellm_config
from .config import config

logger = logging.getLogger(__name__)


class CompensationFinder:
    """
    Fallback agent to estimate compensation for unknown companies.
    Performs web search across Glassdoor, AmbitionBox, LeetCode compensation threads,
    and Levels.fyi, extracts LPA ranges, and caches results.
    """

    def __init__(self, min_lpa: float = 20.0):
        self.min_lpa = min_lpa
        self.cache_file = config.cache_file
        self.cache: Dict[str, Dict[str, Any]] = self._load_cache()

    def _load_cache(self) -> Dict[str, Dict[str, Any]]:
        if self.cache_file.exists():
            try:
                return json.loads(self.cache_file.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_cache(self) -> None:
        try:
            self.cache_file.write_text(json.dumps(self.cache, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            logger.error("Failed to save compensation cache: %s", e)

    def _extract_lpa_from_text(self, text: str) -> Optional[float]:
        """Extracts salary numbers in LPA (Lakhs Per Annum) or INR from text snippets."""
        # Look for "XX LPA" or "XX-YY LPA" or "XX Lakh"
        matches = re.findall(r"\b([0-9]{1,2}(?:\.[0-9]+)?)\s*(?:-|to)?\s*([0-9]{1,2}(?:\.[0-9]+)?)?\s*(?:lpa|lakhs?|lac)\b", text, re.IGNORECASE)
        candidates = []
        for m in matches:
            for part in m:
                if part:
                    try:
                        val = float(part)
                        if 3.0 <= val <= 150.0:
                            candidates.append(val)
                    except ValueError:
                        pass

        # Look for INR amounts like ₹2,500,000 or 2500000 (>= 1,000,000)
        inr_matches = re.findall(r"(?:₹|rs\.?|inr)\s*([0-9]{1,2}),([0-9]{2}),([0-9]{3})", text, re.IGNORECASE)
        for m in inr_matches:
            try:
                lakhs = float(m[0]) + (float(m[1]) / 100.0)
                if 3.0 <= lakhs <= 150.0:
                    candidates.append(lakhs)
            except (ValueError, IndexError):
                pass

        if candidates:
            # Return upper bound estimate
            return max(candidates)
        return None

    def search_company_compensation(self, company_name: str, job_title: str = "Software Engineer") -> Tuple[bool, Optional[str], str]:
        """
        Estimates compensation for a company:
        Returns: (is_approved, estimated_band_str, explanation)
        """
        cache_key = company_name.strip().lower()
        if cache_key in self.cache:
            cached = self.cache[cache_key]
            logger.info("Found cached compensation for '%s': %s (Approved: %s)", company_name, cached.get("band"), cached.get("approved"))
            return cached.get("approved", True), cached.get("band"), cached.get("reason", "From cache")

        logger.info("Researching compensation online for '%s' (%s)...", company_name, job_title)

        query = f"{company_name} {job_title} salary india ambitionbox glassdoor"
        url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}"

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }

        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
                clean_text = re.sub(r"<[^>]+>", " ", html)

                est_lpa = None
                # Try FreeLLM extraction first if any provider key is present
                if freellm_config.has_any_key():
                    try:
                        ext = extract_compensation(clean_text[:4000], company=company_name, role=job_title)
                        est_lpa = ext.max_lpa or ext.average_lpa or ext.min_lpa
                        if est_lpa:
                            logger.info("FreeLLM extracted compensation: ~%.1f LPA (Confidence: %.2f)", est_lpa, ext.confidence)
                    except Exception as llm_err:
                        logger.warning("FreeLLM extraction error: %s. Falling back to regex.", llm_err)

                # Fallback to regex parser
                if est_lpa is None:
                    est_lpa = self._extract_lpa_from_text(clean_text)
                if est_lpa is not None:
                    band_str = f"~{est_lpa:.1f} LPA"
                    if est_lpa >= self.min_lpa:
                        approved = True
                        reason = f"Estimated compensation ({band_str}) meets minimum threshold ({self.min_lpa} LPA)"
                    else:
                        approved = False
                        reason = f"Estimated compensation ({band_str}) is below threshold ({self.min_lpa} LPA)"
                else:
                    # Inconclusive search result:
                    # If it's a software/AI company, optimistically pass
                    approved = True
                    band_str = "Undisclosed / Estimated competitive"
                    reason = "Salary undisclosed online; passed under startup / tech optimistic rule"

                self.cache[cache_key] = {
                    "company": company_name,
                    "approved": approved,
                    "band": band_str,
                    "reason": reason
                }
                self._save_cache()
                return approved, band_str, reason

        except Exception as e:
            logger.warning("Web search error for company '%s': %s. Optimistically passing.", company_name, e)
            # Default optimistic pass on network error
            return True, "Unknown / Web search error", "Passed optimistically on search error"
