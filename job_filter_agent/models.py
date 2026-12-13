from dataclasses import dataclass, field, asdict
from typing import Optional, Dict, Any


@dataclass
class FilterDecision:
    decision: str  # "YES" or "NO"
    reason: str  # e.g. "TIER1_ALLOWLIST", "STARTUP_ALLOWLIST", "DENYLIST", "EXCEEDS_MAX_YOE", "SENIOR_TITLE", "COMP_FOUND_PASS", "COMP_BELOW_THRESHOLD"
    explanation: str
    extracted_yoe: Optional[float] = None
    matched_company: Optional[str] = None
    company_tier: Optional[str] = None  # "Tier 1 MNC", "Funded Startup", "Denylisted", "Discovered", "Unknown"
    estimated_tc_lpa: Optional[str] = None
    confidence: float = 1.0
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
