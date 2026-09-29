"""
Deterministic application skip rules.
These are hard-coded, non-agentic guards checked synchronously before any job
is enqueued for CDP browser execution. They are the single source of truth for
which jobs the application agent must NOT attempt.

Skip categories:
  1. EASY_APPLY    — LinkedIn Easy Apply jobs (user applies manually on LinkedIn)
  2. SKIP_COMPANY  — Giant tech employers whose portals are too complex / have
                     identity-verification flows the agent cannot handle, or that
                     the operator explicitly wants to apply to manually.

Return value: (should_skip: bool, reason: str)
The reason string is stored verbatim in the task record so the dashboard can
show it in the right panel under the Application stage.
"""

from __future__ import annotations

import re
from typing import Tuple

from shared.blocked_companies import (
    evaluate_company_policy,
    get_blocked_companies_config,
    DEFAULT_SKIP_COMPANIES,
)

# Backward compatibility export
SKIP_COMPANIES: list[str] = DEFAULT_SKIP_COMPANIES

# URL-pattern skip-list (regex, case-insensitive, matched against apply_url)
EASY_APPLY_URL_PATTERNS: list[str] = [
    r"linkedin\.com/jobs/view/",   # LinkedIn Easy Apply keeps users on LinkedIn
]


def is_easy_apply(apply_url: str, apply_type: str = "") -> bool:
    """
    Returns True if this job uses LinkedIn Easy Apply.
    Uses two signals:
      • apply_type field stored by the scraper ('easy_apply')
      • apply_url still pointing to linkedin.com/jobs/view/ (fallback)
    """
    if apply_type and apply_type.lower() == "easy_apply":
        return True
    if apply_url:
        for pat in EASY_APPLY_URL_PATTERNS:
            if re.search(pat, apply_url, re.IGNORECASE):
                return True
    return False


def is_skip_company(company_name: str) -> bool:
    """Returns True if the company is blocked or in the skip-list."""
    is_blocked, cat, _ = evaluate_company_policy(company_name)
    return is_blocked


def evaluate_skip(apply_url: str, apply_type: str, company_name: str) -> Tuple[bool, str]:
    """
    Single entry-point for all skip logic.
    Returns:
        (True,  reason_string)  — job MUST be skipped; reason is stored on the task.
        (False, "")             — job is eligible for automated application.
    """
    if is_easy_apply(apply_url, apply_type):
        return (
            True,
            "SKIPPED_EASY_APPLY: This is a LinkedIn Easy Apply job. "
            "The application agent does not handle Easy Apply — "
            "please apply manually on LinkedIn. Re-triggering this job "
            "later will raise this same error so it remains visible in the dashboard."
        )

    is_blocked, category, reason = evaluate_company_policy(company_name)
    if is_blocked:
        return (True, reason)

    return (False, "")

