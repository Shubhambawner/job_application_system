"""
profile_loader.py — Candidate Profile I/O

Single source of truth: Supabase `tasks` table (`id: "master_profile"`).
  - 100% Supabase-native: No local JSON profile or SQLite dependencies.
"""
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)

DEFAULT_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://pxvpyxgqfqucisffomzg.supabase.co")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "YOUR_SUPABASE_PUBLISHABLE_KEY")

_supabase_client = None


def _get_client():
    global _supabase_client
    if _supabase_client is None:
        from supabase import create_client
        _supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _supabase_client


def get_raw_profile_entries(profile_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """
    Returns all profile fields as [{label, value, description}] directly from Supabase.
    """
    try:
        client = _get_client()
        res = client.table("tasks").select("profile_snapshot").eq("id", "master_profile").limit(1).execute()
        if res.data and res.data[0].get("profile_snapshot"):
            entries = res.data[0]["profile_snapshot"].get("entries", [])
            if entries:
                return entries
    except Exception as e:
        logger.error("Supabase profile read error: %s", e)

    return []


def get_raw_profile_json(profile_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Returns profile in the standard {entries: [...]} wrapper format.
    Used by dashboard and API routes.
    """
    return {"entries": get_raw_profile_entries(profile_path)}


def load_candidate_profile(profile_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Returns a flat {label: value} dict for all profile fields directly from Supabase.
    Injects the local resume file path if present.
    """
    entries = get_raw_profile_entries(profile_path)
    flat: Dict[str, Any] = {e["label"]: e["value"] for e in entries if e.get("label")}

    # Always ensure resume_file_path points to the local resolved path
    local_resume = DEFAULT_STATIC_DIR / "resume.pdf"
    if local_resume.exists():
        flat["resume_file_path"] = str(local_resume.resolve())

    return flat


def save_candidate_profile(
    updated_entries: List[Dict[str, Any]],
    profile_path: Optional[Path] = None  # kept for backward compat, unused
) -> int:
    """
    Upserts all entries into Supabase master_profile (primary source of truth).
    Returns count of rows saved.
    """
    now = datetime.now(timezone.utc).isoformat()
    try:
        client = _get_client()
        client.table("tasks").upsert({
            "id": "master_profile",
            "job_url": "system://profile",
            "portal_family": "system",
            "mode": "system",
            "status": "SYSTEM",
            "profile_snapshot": {"entries": updated_entries},
            "summary": "Master Candidate Profile",
            "updated_at": now
        }).execute()
        logger.info("Saved %d profile fields to Supabase master_profile", len(updated_entries))
        return len(updated_entries)
    except Exception as e:
        logger.error("Failed to save profile to Supabase: %s", e)
        return 0


