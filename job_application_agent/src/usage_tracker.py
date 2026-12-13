import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional

from .config import config

logger = logging.getLogger(__name__)

AUDIT_FILE = config.audit_file


class UsageTracker:
    """Tracks and logs detailed token usage, model telemetry, and execution audit trails for all job applications."""

    def __init__(self, audit_file: Optional[Path] = None):
        self.audit_file = audit_file or config.audit_file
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

    def extract_telemetry(self, usage: Dict[str, Any], model: str = "unknown") -> Dict[str, Any]:
        """Normalizes token telemetry across different model responses."""
        return {
            "model": model,
            "input_tokens": int(usage.get("input_tokens", 0)),
            "output_tokens": int(usage.get("output_tokens", 0)),
            "thinking_tokens": int(usage.get("thinking_tokens", 0)),
            "cache_read_tokens": int(usage.get("cache_read_tokens", 0)),
            "total_tokens": int(usage.get("total_tokens", 0)),
        }

    def format_usage_str(self, usage: Dict[str, Any], model: str = "") -> str:
        """Formats clean human-readable token metrics without dollar cost."""
        in_tok = usage.get("input_tokens", 0)
        out_tok = usage.get("output_tokens", 0)
        think_tok = usage.get("thinking_tokens", 0)
        cache_tok = usage.get("cache_read_tokens", 0)
        tot_tok = usage.get("total_tokens", 0)
        model_str = f" | Model: {model}" if model else ""
        return f"Total Tokens: {tot_tok:,} (In: {in_tok:,} | Out: {out_tok:,} | Thinking: {think_tok:,} | CacheRead: {cache_tok:,}){model_str}"

    def calculate_cost(self, usage: Dict[str, Any]) -> float:
        """Legacy compatibility hook - user subscription operates on quotas rather than per-token metered USD."""
        return 0.0

    def log_application_run(
        self,
        job_url: str,
        portal_family: str,
        status: str,
        duration_seconds: float,
        usage: Dict[str, Any],
        model: str = "unknown",
        engine: str = "unknown",
        mode: str = "test",
        summary: str = "",
        screenshot_path: Optional[str] = None
    ) -> Dict[str, Any]:
        telemetry = self.extract_telemetry(usage, model)
        record = {
            "id": f"app_{int(datetime.now(timezone.utc).timestamp() * 1000)}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "job_url": job_url,
            "portal_family": portal_family,
            "mode": mode,
            "status": status,
            "engine": engine,
            "duration_seconds": round(duration_seconds, 2),
            "usage": telemetry,
            "summary": summary,
            "screenshot_path": screenshot_path
        }
        self.records.append(record)
        self._save()
        return record

    def get_summary_stats(self) -> Dict[str, Any]:
        total_runs = len(self.records)
        total_input = sum(r.get("usage", {}).get("input_tokens", 0) for r in self.records)
        total_output = sum(r.get("usage", {}).get("output_tokens", 0) for r in self.records)
        total_thinking = sum(r.get("usage", {}).get("thinking_tokens", 0) for r in self.records)
        total_cache = sum(r.get("usage", {}).get("cache_read_tokens", 0) for r in self.records)
        total_tokens = sum(r.get("usage", {}).get("total_tokens", 0) for r in self.records)
        successful_runs = sum(1 for r in self.records if "READY" in r.get("status", "") or "SUBMIT" in r.get("status", ""))

        models_used: Dict[str, int] = {}
        for r in self.records:
            m = r.get("usage", {}).get("model", "unknown")
            models_used[m] = models_used.get(m, 0) + 1

        return {
            "total_applications": total_runs,
            "successful_runs": successful_runs,
            "models_breakdown": models_used,
            "total_tokens_consumed": total_tokens,
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "total_thinking_tokens": total_thinking,
            "total_cache_read_tokens": total_cache,
        }

