import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

AUDIT_FILE = Path(__file__).resolve().parent.parent / "logs" / "audit_trail.json"


class UsageTracker:
    """Tracks and logs detailed token usage, operational costs, and audit trails for all job applications."""

    # Default pricing per million tokens (USD)
    PRICING = {
        "input": 0.10,
        "cache_read": 0.025,
        "output": 0.40,
    }

    def __init__(self, audit_file: Path = AUDIT_FILE):
        self.audit_file = audit_file
        self.audit_file.parent.mkdir(parents=True, exist_ok=True)
        self.records = self._load()

    def _load(self) -> list:
        if not self.audit_file.exists():
            return []
        try:
            return json.loads(self.audit_file.read_text(encoding="utf-8"))
        except Exception as e:
            logger.error("Failed to read audit file: %s", e)
            return []

    def _save(self) -> None:
        try:
            self.audit_file.write_text(json.dumps(self.records, indent=2), encoding="utf-8")
        except Exception as e:
            logger.error("Failed to write audit file: %s", e)

    def calculate_cost(self, usage: Dict[str, Any]) -> float:
        input_tokens = usage.get("input_tokens", 0)
        cache_read_tokens = usage.get("cache_read_tokens", 0)
        output_tokens = usage.get("output_tokens", 0) + usage.get("thinking_tokens", 0)

        # Non-cached input tokens
        billable_input = max(0, input_tokens - cache_read_tokens)

        cost = (
            (billable_input / 1_000_000) * self.PRICING["input"]
            + (cache_read_tokens / 1_000_000) * self.PRICING["cache_read"]
            + (output_tokens / 1_000_000) * self.PRICING["output"]
        )
        return round(cost, 6)

    def log_application_run(
        self,
        job_url: str,
        portal_family: str,
        status: str,
        duration_seconds: float,
        mode: str = "test",
        summary: str = "",
        screenshot_path: Optional[str] = None
    ) -> Dict[str, Any]:
        cost_usd = self.calculate_cost(usage)
        record = {
            "id": f"app_{int(datetime.now(timezone.utc).timestamp() * 1000)}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "job_url": job_url,
            "portal_family": portal_family,
            "mode": mode,
            "status": status,
            "duration_seconds": round(duration_seconds, 2),
            "usage": usage,
            "cost_usd": cost_usd,
            "summary": summary,
            "screenshot_path": screenshot_path
        }
        self.records.append(record)
        self._save()
        return record


    def get_summary_stats(self) -> Dict[str, Any]:
        total_runs = len(self.records)
        total_tokens = sum(r.get("usage", {}).get("total_tokens", 0) for r in self.records)
        total_cost = sum(r.get("cost_usd", 0.0) for r in self.records)
        successful_runs = sum(1 for r in self.records if "READY" in r.get("status", "") or "APPLIED" in r.get("status", ""))

        return {
            "total_applications": total_runs,
            "successful_runs": successful_runs,
            "total_tokens_consumed": total_tokens,
            "total_cost_usd": round(total_cost, 4),
        }
