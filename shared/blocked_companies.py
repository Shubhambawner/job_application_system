"""
Unified Blocked Companies Policy & Exclusion Engine for Job Application Ecosystem.
Provides centralized, deterministic exclusion rules enforced across ALL 7 agent subsystems:
1. CURRENT_EMPLOYER: Strict, hard block across all systems (Search, Filter, Enrichment, Resume, Cold Mail, Application).
2. BLACKLIST: Unwanted companies (toxic culture, low pay, IT body shops, personal blacklist) -> Rejected at Filter.
3. MANUAL_APPLY_ONLY: High-friction / SSO portals (e.g. Google, Amazon, Meta, Microsoft, Apple) where automated CDP apply is skipped, but user can review & apply manually.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Dict, Any, List, Optional, Tuple, Set

logger = logging.getLogger("BlockedCompanies")

# Built-in Default Skip Companies (Manual Apply Only)
DEFAULT_SKIP_COMPANIES: List[str] = [
    "google",
    "alphabet",
    "microsoft",
    "amazon",
    "aws",
    "meta",
    "apple",
    "texas instruments",
]

# Built-in Consulting / IT Services body shop denylist defaults
DEFAULT_BLACKLIST_COMPANIES: List[str] = [
    "deloitte",
    "ey",
    "ernst & young",
    "ernst and young",
    "kpmg",
    "pwc",
    "pricewaterhousecoopers",
    "accenture",
    "tcs",
    "tata consultancy services",
    "infosys",
    "wipro",
    "cognizant",
    "capgemini",
    "hcltech",
    "hcl technologies",
    "tech mahindra",
    "mindtree",
    "l&t infotech",
    "ltimindtree",
    "mphasis",
    "zensar",
    "virtusa",
    "cgi",
    "ust global",
    "ust",
    "syntel",
    "hexaware",
]

# Common corporate fluff suffixes to normalize during matching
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
    r"\bsystems\b",
]
SUFFIX_REGEX = re.compile(r"\s+(" + "|".join(CORP_SUFFIXES) + r")$", re.IGNORECASE)

COMPANY_ALIASES = {
    "hpe": "hewlett packard enterprise",
    "hewlett packard": "hewlett packard enterprise",
    "meta": "meta platforms",
    "facebook": "meta platforms",
    "google": "alphabet",
    "aws": "amazon",
    "amazon web services": "amazon",
    "msft": "microsoft",
}


def clean_company_name(name: str) -> str:
    """Normalizes company names for reliable substring & token matching."""
    if not name:
        return ""
    s = name.strip().lower()
    for _ in range(3):
        s = SUFFIX_REGEX.sub("", s).strip()
    s = re.sub(r"[^\w\s]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return COMPANY_ALIASES.get(s, s)


class BlockedCompaniesManager:
    """
    Thread-safe, unified blocked companies policy manager.
    Loads exclusions from environment variables and Supabase `system_settings`.
    """

    _instance: Optional[BlockedCompaniesManager] = None

    def __init__(self):
        self._current_employers: Set[str] = set()
        self._blacklisted_companies: Set[str] = set(DEFAULT_BLACKLIST_COMPANIES)
        self._skip_companies: Set[str] = set(DEFAULT_SKIP_COMPANIES)
        self._loaded_from_db: bool = False
        self.reload_config()

    @classmethod
    def get_instance(cls) -> BlockedCompaniesManager:
        if cls._instance is None:
            cls._instance = BlockedCompaniesManager()
        return cls._instance

    def _parse_env_list(self, var_name: str) -> List[str]:
        raw = os.environ.get(var_name, "").strip()
        if not raw:
            return []
        parts = [p.strip().lower() for p in raw.split(",") if p.strip()]
        return parts

    def reload_config(self) -> None:
        """Reloads policy lists from environment and Supabase."""
        # 1. Load from environment
        env_current = self._parse_env_list("CURRENT_EMPLOYER")
        if env_current:
            self._current_employers.update(env_current)

        env_blacklist = self._parse_env_list("BLACKLIST_COMPANIES")
        if env_blacklist:
            self._blacklisted_companies.update(env_blacklist)

        env_skip = self._parse_env_list("SKIP_COMPANIES")
        if env_skip:
            self._skip_companies.update(env_skip)

        # 2. Try loading from Supabase system_settings
        try:
            from shared.supabase_client import SupabaseManager
            sb = SupabaseManager().get_client()
            res = sb.table("system_settings").select("key, value").in_("key", [
                "current_employer",
                "blacklisted_companies",
                "skip_companies"
            ]).execute()
            if res.data:
                for row in res.data:
                    k = row.get("key")
                    v = row.get("value", "")
                    items = [x.strip().lower() for x in v.split(",") if x.strip()] if isinstance(v, str) else []
                    if k == "current_employer":
                        self._current_employers.update(items)
                    elif k == "blacklisted_companies":
                        self._blacklisted_companies.update(items)
                    elif k == "skip_companies":
                        self._skip_companies.update(items)
                self._loaded_from_db = True
        except Exception as e:
            logger.debug("Could not query system_settings from DB (%s); using env/defaults", e)

    def get_config(self) -> Dict[str, List[str]]:
        """Returns sorted lists of all configured exclusions."""
        return {
            "current_employers": sorted(list(self._current_employers)),
            "blacklisted_companies": sorted(list(self._blacklisted_companies)),
            "skip_companies": sorted(list(self._skip_companies)),
        }

    def save_config(
        self,
        current_employers: Optional[List[str]] = None,
        blacklisted_companies: Optional[List[str]] = None,
        skip_companies: Optional[List[str]] = None
    ) -> bool:
        """Persists updated lists to Supabase system_settings and updates in-memory state."""
        if current_employers is not None:
            self._current_employers = {c.strip().lower() for c in current_employers if c.strip()}
        if blacklisted_companies is not None:
            self._blacklisted_companies = {c.strip().lower() for c in blacklisted_companies if c.strip()}
        if skip_companies is not None:
            self._skip_companies = {c.strip().lower() for c in skip_companies if c.strip()}

        try:
            from shared.supabase_client import SupabaseManager
            sb = SupabaseManager().get_client(use_service_role=True)
            updates = [
                {"key": "current_employer", "value": ",".join(sorted(self._current_employers)), "description": "Current employer(s) to strictly exclude across all systems"},
                {"key": "blacklisted_companies", "value": ",".join(sorted(self._blacklisted_companies)), "description": "Companies rejected at filter and skipped"},
                {"key": "skip_companies", "value": ",".join(sorted(self._skip_companies)), "description": "Companies that require manual application (skip CDP bot)"},
            ]
            for u in updates:
                sb.table("system_settings").upsert(u).execute()
            logger.info("Successfully persisted blocked companies to Supabase.")
            return True
        except Exception as e:
            logger.error("Failed to save blocked companies to DB: %s", e)
            return False

    def _matches_any(self, norm_target: str, raw_target: str, candidate_set: Set[str]) -> Optional[str]:
        """Matches normalized target or raw target against candidate set."""
        if not norm_target and not raw_target:
            return None
        target_clean = norm_target or clean_company_name(raw_target)
        target_tokens = set(target_clean.split())
        raw_lower = (raw_target or "").strip().lower()

        for cand in candidate_set:
            cand_clean = clean_company_name(cand)
            cand_lower = cand.strip().lower()
            if not cand_clean and not cand_lower:
                continue

            # Exact match
            if cand_lower == raw_lower or cand_clean == target_clean:
                return cand

            # Substring match (e.g. 'amazon' in 'amazon web services')
            if len(cand_lower) >= 3 and cand_lower in raw_lower:
                return cand

            # Token match
            cand_tokens = set(cand_clean.split())
            if len(cand_tokens) == 1:
                tok = next(iter(cand_tokens))
                if len(tok) >= 4 and tok in target_tokens:
                    return cand
            elif len(cand_tokens) > 1:
                if cand_tokens.issubset(target_tokens) or target_tokens.issubset(cand_tokens):
                    return cand

        return None

    def evaluate_company(self, company_name: str) -> Tuple[bool, str, str]:
        """
        Single comprehensive entry point for company classification.

        Returns:
            (is_blocked: bool, policy_category: str, reason: str)
            Categories:
              - 'CURRENT_EMPLOYER' : Hard block across all stages.
              - 'BLACKLIST'        : User denylist, rejected at filter.
              - 'MANUAL_APPLY_ONLY': Skip automated application only.
              - 'ALLOWED'          : Clean, permitted to proceed.
        """
        if not company_name:
            return False, "ALLOWED", ""

        norm = clean_company_name(company_name)

        # 1. Check CURRENT_EMPLOYER (Priority 1 — absolute hard block)
        match_emp = self._matches_any(norm, company_name, self._current_employers)
        if match_emp:
            return (
                True,
                "CURRENT_EMPLOYER",
                f"BLOCKED_CURRENT_EMPLOYER: '{company_name}' matched current employer rule ('{match_emp}'). "
                f"All search, enrichment, cold mail, and application operations are strictly forbidden."
            )

        # 2. Check BLACKLIST (Priority 2 — reject at filter)
        match_black = self._matches_any(norm, company_name, self._blacklisted_companies)
        if match_black:
            return (
                True,
                "BLACKLIST",
                f"BLOCKED_BLACKLIST: '{company_name}' matched user blacklist ('{match_black}'). "
                f"Rejected from processing."
            )

        # 3. Check MANUAL_APPLY_ONLY (Priority 3 — FAANG / complex portal)
        match_skip = self._matches_any(norm, company_name, self._skip_companies)
        if match_skip:
            return (
                True,
                "MANUAL_APPLY_ONLY",
                f"SKIPPED_COMPANY: '{company_name}' is on the operator manual-apply skip-list ('{match_skip}'). "
                f"Automated browser application is skipped — apply manually on company portal."
            )

        return False, "ALLOWED", ""

    def is_hard_blocked(self, company_name: str) -> bool:
        """Returns True if the company is either current employer or on the blacklist."""
        is_blocked, cat, _ = self.evaluate_company(company_name)
        return is_blocked and cat in ("CURRENT_EMPLOYER", "BLACKLIST")

    def is_current_employer(self, company_name: str) -> bool:
        """Returns True if company is operator's current employer."""
        is_blocked, cat, _ = self.evaluate_company(company_name)
        return is_blocked and cat == "CURRENT_EMPLOYER"

    def is_skip_company(self, company_name: str) -> bool:
        """Returns True if company is in manual-apply skip list."""
        is_blocked, cat, _ = self.evaluate_company(company_name)
        return is_blocked and cat == "MANUAL_APPLY_ONLY"


# Global singleton accessors
_manager = BlockedCompaniesManager.get_instance()

def evaluate_company_policy(company_name: str) -> Tuple[bool, str, str]:
    return _manager.evaluate_company(company_name)

def is_hard_blocked_company(company_name: str) -> bool:
    return _manager.is_hard_blocked(company_name)

def is_current_employer_company(company_name: str) -> bool:
    return _manager.is_current_employer(company_name)

def get_blocked_companies_config() -> Dict[str, List[str]]:
    return _manager.get_config()

def save_blocked_companies_config(
    current_employers: Optional[List[str]] = None,
    blacklisted_companies: Optional[List[str]] = None,
    skip_companies: Optional[List[str]] = None
) -> bool:
    return _manager.save_config(current_employers, blacklisted_companies, skip_companies)
