import csv
import json
import logging
import re
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, Set

from .config import config

logger = logging.getLogger(__name__)

# Common corporate suffixes and fluff terms to strip for relaxed matching
CORP_SUFFIXES = [
    r"\binc\b\.?",
    r"\bllc\b\.?",
    r"\bltd\b\.?",
    r"\bpvt\b\.?",
    r"\bprivate\s+limited\b",
    r"\bpvt\s+ltd\b",
    r"\bcorporation\b",
    r"\bcorp\b\.?",
    r"\btechnologies\b",
    r"\btechnology\b",
    r"\bservices\b",
    r"\bsolutions\b",
    r"\benterprises?\b",
    r"\bsoftware\b",
    r"\bindia\b",
    r"\blabs\b",
    r"\bgroup\b",
    r"\bholdings\b",
    r"\bglobal\b",
    r"\bsystems\b"
]
SUFFIX_REGEX = re.compile(r"\s+(" + "|".join(CORP_SUFFIXES) + r")$", re.IGNORECASE)

# Special alias mapping for well-known tech corporations
COMPANY_ALIASES = {
    "hpe": "hewlett packard enterprise",
    "hewlett packard": "hewlett packard enterprise",
    "hewlett packard enterprise": "hewlett packard enterprise",
    "meta": "meta platforms",
    "facebook": "meta platforms",
    "google": "alphabet",
    "alphabet": "alphabet",
    "aws": "amazon",
    "amazon web services": "amazon",
    "msft": "microsoft"
}


def clean_company_name(name: str) -> str:
    """
    Normalizes company names for relaxed matching:
    - Lowercases
    - Strips legal suffixes (Inc, LLC, Pvt Ltd, India, Technologies...)
    - Removes punctuation
    - Resolves common aliases
    """
    if not name:
        return ""

    s = name.strip().lower()

    # Repeatedly strip trailing corporate suffixes
    for _ in range(3):
        s = SUFFIX_REGEX.sub("", s).strip()

    # Remove all non-alphanumeric chars except space
    s = re.sub(r"[^\w\s]", "", s)
    s = re.sub(r"\s+", " ", s).strip()

    # Check alias
    return COMPANY_ALIASES.get(s, s)


class CompanyMatcher:
    """
    High-performance, relaxed company classifier.
    Categorizes companies into:
    1. Denylisted ('bad'): Mass recruiters, IT service body shops, low-quality startups.
    2. Tier 1 High-Paying Allowlist: Top MNCs with >= 35 LPA TC upper bound.
    3. Funded Startup Allowlist: 22k+ Crunchbase 3M+ startups (excluding any bad companies).
    4. Unknown / Needs Compensation Lookup.
    """

    def __init__(self):
        self.bad_companies: Dict[str, Dict[str, Any]] = {}
        self.tier1_companies: Dict[str, Dict[str, Any]] = {}
        self.startup_companies: Dict[str, Dict[str, Any]] = {}

        self.normalized_bad: Dict[str, str] = {}
        self.normalized_tier1: Dict[str, str] = {}
        self.normalized_startups: Dict[str, str] = {}

        self._load_datasets()

    def _load_datasets(self) -> None:
        """Loads all reference datasets and applies strict exclusion of bad companies from startups."""
        # 1. Load bad_companies.md (has 'bad' and 'good' sections)
        if config.bad_companies_md.exists():
            try:
                content = config.bad_companies_md.read_text(encoding="utf-8")
                match = re.search(r"\{.*\}", content, re.DOTALL)
                if match:
                    data = json.loads(match.group(0))
                    # Load bad companies
                    for name, details in data.get("bad", {}).items():
                        norm = clean_company_name(name)
                        if norm:
                            self.bad_companies[name] = details
                            self.normalized_bad[norm] = name

                    # Load good companies from bad_companies.md into tier1
                    for name, details in data.get("good", {}).items():
                        norm = clean_company_name(name)
                        if norm:
                            self.tier1_companies[name] = {
                                "tc_lpa": details.get("pay_range", "35-50+"),
                                "tier": details.get("tier", "Top MNC"),
                                "flag": details.get("flag", "")
                            }
                            self.normalized_tier1[norm] = name
            except Exception as e:
                logger.error("Error loading %s: %s", config.bad_companies_md, e)

        # 2. Load master_companies_35lpa_upper_bound.csv into Tier 1 allowlist
        if config.master_companies_csv.exists():
            try:
                with open(config.master_companies_csv, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        raw_name = row.get("company", "").strip()
                        if not raw_name:
                            continue
                        norm = clean_company_name(raw_name)
                        self.tier1_companies[raw_name] = {
                            "tc_lpa": row.get("concrete_tc_lpa", "35+"),
                            "tier": "Tier 1 MNC",
                            "status": row.get("data_status", "")
                        }
                        if norm:
                            self.normalized_tier1[norm] = raw_name
            except Exception as e:
                logger.error("Error loading %s: %s", config.master_companies_csv, e)

        # 3. Load crunchbase_3M_consolidated - crunchbase_output.csv
        # CRITICAL: Exclude any company that is present in the bad list!
        if config.crunchbase_csv.exists():
            try:
                with open(config.crunchbase_csv, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    excluded_count = 0
                    for row in reader:
                        raw_name = row.get("name", "").strip()
                        if not raw_name:
                            continue
                        norm = clean_company_name(raw_name)

                        # Check if company is in bad list
                        if norm in self.normalized_bad:
                            excluded_count += 1
                            continue

                        self.startup_companies[raw_name] = {
                            "categories": row.get("categories", ""),
                            "funding_usd": row.get("funding_total_usd", ""),
                            "website": row.get("website", ""),
                            "linkedin": row.get("linkedin", ""),
                            "city": row.get("city", "")
                        }
                        if norm:
                            self.normalized_startups[norm] = raw_name

                logger.info("Loaded %d startups (excluded %d matching bad companies).", len(self.startup_companies), excluded_count)
            except Exception as e:
                logger.error("Error loading %s: %s", config.crunchbase_csv, e)

        logger.info(
            "CompanyMatcher initialized: %d bad companies, %d Tier-1 allowlist companies, %d startup companies.",
            len(self.bad_companies),
            len(self.tier1_companies),
            len(self.startup_companies)
        )

    def _match_in_normalized_dict(self, norm_target: str, norm_dict: Dict[str, str]) -> Optional[str]:
        """
        Relaxed match against a dictionary of {normalized_name: original_name}.
        Tries:
        1. Exact match
        2. Cleaned target matches key as whole words / tokens
        """
        if not norm_target:
            return None

        # 1. Exact match
        if norm_target in norm_dict:
            return norm_dict[norm_target]

        target_tokens = set(norm_target.split())

        # 2. Whole word token matching (e.g. "apple" in "apple inc", but NOT "known" in "unknown")
        for key, original in norm_dict.items():
            key_tokens = set(key.split())
            # If single-word company (>= 4 chars), must be an exact token in target tokens
            if len(key_tokens) == 1:
                token = next(iter(key_tokens))
                if len(token) >= 4 and token in target_tokens:
                    return original
            # If multi-word company, all tokens of key must be present in target tokens
            elif len(key_tokens) > 1:
                if key_tokens.issubset(target_tokens):
                    return original
                if target_tokens.issubset(key_tokens):
                    return original

        return None

    def classify_company(self, company_name: str) -> Tuple[str, Optional[str], Optional[Dict[str, Any]]]:
        """
        Classifies a company name into:
        - ('DENYLIST', matched_name, details)
        - ('TIER1', matched_name, details)
        - ('STARTUP', matched_name, details)
        - ('UNKNOWN', None, None)
        """
        if not company_name:
            return "UNKNOWN", None, None

        norm = clean_company_name(company_name)

        # 1. ALWAYS check Denylist FIRST (to prevent bad companies from sneaking in)
        bad_match = self._match_in_normalized_dict(norm, self.normalized_bad)
        if bad_match:
            return "DENYLIST", bad_match, self.bad_companies.get(bad_match, {})

        # 2. Check Tier 1 High-Paying Allowlist
        tier1_match = self._match_in_normalized_dict(norm, self.normalized_tier1)
        if tier1_match:
            return "TIER1", tier1_match, self.tier1_companies.get(tier1_match, {})

        # 3. Check Funded Startup Allowlist
        startup_match = self._match_in_normalized_dict(norm, self.normalized_startups)
        if startup_match:
            return "STARTUP", startup_match, self.startup_companies.get(startup_match, {})

        return "UNKNOWN", None, None
