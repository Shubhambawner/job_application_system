import json
import re
import threading
from pathlib import Path
from urllib.parse import urlparse
from typing import List, Optional, Dict

# ─────────────────────────────────────────────────────────────────────────────
# Model + Engine Registry
# Every model id is really a (engine, cli_model[, effort]) triple. The mapping,
# fallback cascade, and default picks all live in config/models.json so new
# models/engines can be added or reordered without touching this file.
# ─────────────────────────────────────────────────────────────────────────────
MODELS_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "models.json"


def _load_models_config() -> Dict:
    with open(MODELS_CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


_config = _load_models_config()
MODEL_REGISTRY: Dict[str, Dict[str, str]] = _config["models"]
MODEL_CASCADE: List[str] = _config["cascade"]
OSS_CHEAP_MODEL: str = _config["recommended"]["known_portal"]
RELIABLE_MODEL: str = _config["recommended"]["unknown_portal"]

# Back-compat aliases some callers may still import
CLAUDE_HAIKU_LOW = "claude-haiku-low"
CLAUDE_HAIKU_HIGH = "claude-haiku-high"
HIGH_REASONING_MODELS: List[str] = MODEL_CASCADE[MODEL_CASCADE.index("gemini-3.8-flash-high"):]
LOW_COST_MODELS: List[str] = [m for m in MODEL_CASCADE if m not in HIGH_REASONING_MODELS]


def get_model_config(model: str) -> Optional[Dict[str, str]]:
    """Returns the {engine, cli_model, [effort]} registry entry for a model id, or None."""
    return MODEL_REGISTRY.get(model)


def is_claude_model(model: str) -> bool:
    """True if `model` is routed through the `claude` CLI rather than `agy`."""
    cfg = MODEL_REGISTRY.get(model)
    return bool(cfg) and cfg["engine"] == "claude"


def get_claude_cli_config(model: str) -> Optional[Dict[str, str]]:
    """Returns {cli_model, effort} for a claude-engine model id, or None (incl. for agy models)."""
    cfg = MODEL_REGISTRY.get(model)
    if cfg and cfg["engine"] == "claude":
        return cfg
    return None


class RollingModelDispatcher:
    """
    Tracks per-model success/failure stats.
    The rolling round-robin dispatch logic was removed — routing is now
    deterministic (cheap tier first for known portals, reliable tier for unknown).
    Kept for backward compatibility and stats recording.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._model_stats: Dict[str, Dict[str, int]] = {
            model_id: {"success": 0, "fail": 0} for model_id in MODEL_REGISTRY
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


KNOWN_ATS_DOMAINS: Dict[str, str] = {
    "myworkdayjobs.com": "workday",
    "workday.com": "workday",
    "ashbyhq.com": "ashby",
    "greenhouse.io": "greenhouse",
    "lever.co": "lever",
    "rippling.com": "rippling",
    "taleo.net": "taleo",
    "smartrecruiters.com": "smartrecruiters",
    "zappyhire.com": "zappyhire",
    "icims.com": "icims",
    "bamboohr.com": "bamboohr",
    "jobvite.com": "jobvite",
    "workable.com": "workable",
    "gr8people.com": "gr8people",
    "brassring.com": "brassring",
    "eightfold.ai": "eightfold",
    "phenom.com": "phenom",
    "phenompeople.com": "phenom",
    "successfactors.com": "successfactors",
    "successfactors.eu": "successfactors",
    "recruitee.com": "recruitee",
    "pinpointhq.com": "pinpoint",
    "breezy.hr": "breezy",
    "personio.com": "personio",
    "personio.de": "personio",
}

KNOWN_SUBDOMAIN_PREFIXES = {
    "careers", "jobs", "career", "apply", "talent", "recruiting",
    "app", "www", "corp", "boards", "portal", "work", "job"
}

KNOWN_TLDS = {
    "com", "org", "net", "io", "co", "ai", "jobs", "dev", "in",
    "uk", "us", "de", "ca", "fr", "tech", "app", "global", "info", "biz"
}

TWO_PART_TLDS = {
    "co.uk", "com.au", "co.in", "com.br", "co.za", "com.sg", "org.uk", "co.jp"
}


def extract_company_from_domain(domain: str) -> str:
    """
    Extracts a clean company name from an unrecognized careers URL domain.
    Example:
        'careers.teradata.com' -> 'teradata'
        'jobs.netflix.com'    -> 'netflix'
        'stripe.com'          -> 'stripe'
    """
    domain = domain.lower().split(":")[0].strip()
    if domain in ["localhost", "127.0.0.1"] or re.match(r"^\d+\.\d+\.\d+\.\d+$", domain):
        return ""

    # Check and strip 2-part TLDs (e.g. .co.uk)
    for tld in TWO_PART_TLDS:
        if domain.endswith("." + tld):
            domain = domain[:-len("." + tld)]
            break
    else:
        parts = domain.split(".")
        if len(parts) > 1 and parts[-1] in KNOWN_TLDS:
            domain = ".".join(parts[:-1])

    parts = [p for p in domain.split(".") if p]
    # Filter out known generic subdomains from the start
    while parts and parts[0] in KNOWN_SUBDOMAIN_PREFIXES:
        parts.pop(0)

    if parts:
        company = parts[0]
        cleaned = re.sub(r"[^a-z0-9_]", "_", company).strip("_")
        if cleaned and not cleaned.isdigit():
            return cleaned
    return ""


def detect_portal(url: str) -> str:
    """
    Classify a job application URL into a recognized ATS portal family
    (e.g. 'workday', 'greenhouse', 'ashby') or an isolated company-specific
    portal family 'custom_<company_name>' (e.g. 'custom_teradata') if unrecognized.
    Falls back to 'generic' only if the domain cannot be parsed.
    """
    parsed = urlparse(url)
    domain = parsed.netloc.lower().split(":")[0].strip()

    # 1. Check recognized multi-tenant ATS platforms
    for ats_domain, ats_family in KNOWN_ATS_DOMAINS.items():
        if ats_domain in domain:
            return ats_family

    # 2. If unrecognised, isolate as custom_<company_name>
    company = extract_company_from_domain(domain)
    if company:
        return f"custom_{company}"

    return "generic"


MEMORY_PORTALS_DIR = Path(__file__).resolve().parent.parent / "memory" / "portals"


def get_recommended_model(url: str, portal_family: str = None) -> str:
    """
    Deterministic Knowledge-Based Model Routing:

    Known portals (playbook exists):
        → cheap tier first (config/models.json: recommended.known_portal)
          If that fails → cascade via get_fallback_model()

    Unknown / generic portals (no playbook):
        → reliable tier directly (config/models.json: recommended.unknown_portal)

    See config/models.json for the full cascade order.
    """
    portal = portal_family or detect_portal(url)
    has_playbook = (
        (MEMORY_PORTALS_DIR / f"{portal}.md").exists()
        or (MEMORY_PORTALS_DIR / portal / "playbook.md").exists()
    )

    if has_playbook and portal != "generic":
        # Known portal with documented playbook → try cheap tier first
        return OSS_CHEAP_MODEL
    else:
        # Unknown / generic portal → go straight to reliable model
        return RELIABLE_MODEL


def get_fallback_model(current_model: str) -> Optional[str]:
    """Returns the next model id in the config/models.json cascade, or None if exhausted."""
    if current_model not in MODEL_CASCADE:
        return None
    idx = MODEL_CASCADE.index(current_model)
    if idx + 1 < len(MODEL_CASCADE):
        return MODEL_CASCADE[idx + 1]
    return None
