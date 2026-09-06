import threading
from pathlib import Path
from urllib.parse import urlparse
from typing import List, Optional, Dict

# ─────────────────────────────────────────────────────────────────────────────
# Model Tier Definitions
# ─────────────────────────────────────────────────────────────────────────────

# Tier: CHEAP  — try first for known portals; burns Group-2 quota (OSS models)
# Characteristics: lower cost, slightly lower accuracy, good with a rich playbook
OSS_CHEAP_MODEL = "gpt-oss-120b-medium"

# Tier: RELIABLE  — primary for unknown portals; falls back from OSS; Group-1 quota
# Characteristics: excellent accuracy, handles complex nested UIs, zero thinking tokens
RELIABLE_MODEL = "gemini-3.6-flash-low"

# Full Group-1 Gemini low-cost family (ordered cheapest → most capable)
GROUP_1_GEMINI_LOW: List[str] = [
    "gemini-3.6-flash-low",
    "gemini-3.7-flash-low",
    "gemini-3.8-flash-low"
]

# Full Group-2 OSS family
GROUP_2_OSS_LOW: List[str] = [
    "gpt-oss-120b-medium"
]

# High-reasoning models — used only when portal is truly unknown / generic
HIGH_REASONING_MODELS: List[str] = [
    "gemini-3.8-flash-high",
    "gemini-3.7-flash-high",
    "gemini-3.1-pro-low"
]

# For backwards-compat reference
LOW_COST_MODELS: List[str] = GROUP_2_OSS_LOW + GROUP_1_GEMINI_LOW


class RollingModelDispatcher:
    """
    Tracks per-model success/failure stats.
    The rolling round-robin dispatch logic was removed — routing is now
    deterministic (OSS first for known, RELIABLE for unknown).
    Kept for backward compatibility and stats recording.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._model_stats: Dict[str, Dict[str, int]] = {
            RELIABLE_MODEL: {"success": 0, "fail": 0},
            OSS_CHEAP_MODEL: {"success": 0, "fail": 0},
        }

    def record_result(self, model: str, success: bool):
        with self._lock:
            if model not in self._model_stats:
                self._model_stats[model] = {"success": 0, "fail": 0}
            key = "success" if success else "fail"
            self._model_stats[model][key] += 1

    def get_stats(self) -> Dict[str, Dict[str, int]]:
        with self._lock:
            return dict(self._model_stats)

    # ── Legacy method kept for callers that haven't been updated yet ──────────
    def get_next_low_cost_model(self) -> str:
        """Deprecated: returns OSS_CHEAP_MODEL unconditionally. Use get_recommended_model() instead."""
        return OSS_CHEAP_MODEL


dispatcher = RollingModelDispatcher()


def detect_portal(url: str) -> str:
    """Classify a job application URL into a known portal family or 'generic'."""
    parsed = urlparse(url)
    domain = parsed.netloc.lower()

    if "myworkdayjobs.com" in domain or "workday.com" in domain:
        return "workday"
    elif "ashbyhq.com" in domain:
        return "ashby"
    elif "greenhouse.io" in domain:
        return "greenhouse"
    elif "lever.co" in domain:
        return "lever"
    elif "rippling.com" in domain:
        return "rippling"
    elif "taleo.net" in domain:
        return "taleo"
    elif "smartrecruiters.com" in domain:
        return "smartrecruiters"
    elif "zappyhire.com" in domain:
        return "zappyhire"
    elif "icims.com" in domain:
        return "icims"
    else:
        return "generic"


MEMORY_PORTALS_DIR = Path(__file__).resolve().parent.parent / "memory" / "portals"


def get_recommended_model(url: str, portal_family: str = None) -> str:
    """
    Deterministic Knowledge-Based Model Routing:

    Known portals (playbook exists):
        → OSS_CHEAP_MODEL first (cheaper, uses Group-2 quota)
          If that fails → cascade via get_fallback_model() → RELIABLE_MODEL

    Unknown / generic portals (no playbook):
        → RELIABLE_MODEL directly (skips OSS; OSS without a playbook tends to fail)

    This implements the agreed-upon hierarchy:
        gpt-oss-120b-medium (cheap, try first for known)
            ↓ on failure
        gemini-3.6-flash-low (reliable, primary for unknown)
            ↓ on failure
        gemini-3.8-flash-high (high reasoning, last resort)
    """
    portal = portal_family or detect_portal(url)
    playbook = MEMORY_PORTALS_DIR / f"{portal}.md"

    if playbook.exists() and portal != "generic":
        # Known portal with documented playbook → try cheap OSS first
        return OSS_CHEAP_MODEL
    else:
        # Unknown / generic portal → go straight to reliable model
        return RELIABLE_MODEL


def get_fallback_model(current_model: str) -> Optional[str]:
    """
    Cascade chain on failure:
      gpt-oss-120b-medium  →  gemini-3.6-flash-low  →  gemini-3.8-flash-low  →  gemini-3.8-flash-high
    """
    cascade = {
        "gpt-oss-120b-medium": "gemini-3.6-flash-low",
        "gemini-3.6-flash-low": "gemini-3.8-flash-low",
        "gemini-3.7-flash-low": "gemini-3.8-flash-low",
        "gemini-3.8-flash-low": "gemini-3.8-flash-high",
    }
    if current_model in cascade:
        return cascade[current_model]
    if current_model in HIGH_REASONING_MODELS:
        idx = HIGH_REASONING_MODELS.index(current_model)
        if idx + 1 < len(HIGH_REASONING_MODELS):
            return HIGH_REASONING_MODELS[idx + 1]
    return None




