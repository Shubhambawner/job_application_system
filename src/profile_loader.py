"""
profile_loader.py — Candidate Profile I/O

Single source of truth: Supabase `candidate_profile` table.
  - On first run (empty table): auto-seeds from static/profile.json
  - No SQLite dependency whatsoever
  - static/profile.json is a read-only bootstrap file only
"""
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)

DEFAULT_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
DEFAULT_PROFILE_PATH = DEFAULT_STATIC_DIR / "profile.json"

SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://pxvpyxgqfqucisffomzg.supabase.co")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "YOUR_SUPABASE_PUBLISHABLE_KEY")

_supabase_client = None


def _get_client():
    global _supabase_client
    if _supabase_client is None:
        from supabase import create_client
        _supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _supabase_client


def _seed_from_file_if_empty() -> None:
    """On first cold start, populate Supabase master_profile from static/profile.json."""
    try:
        client = _get_client()
        res = client.table("tasks").select("id, profile_snapshot").eq("id", "master_profile").limit(1).execute()
        if res.data and res.data[0].get("profile_snapshot", {}).get("entries"):
            return  # Already seeded
        if not DEFAULT_PROFILE_PATH.exists():
            return
        raw = json.loads(DEFAULT_PROFILE_PATH.read_text(encoding="utf-8"))
        entries = raw.get("entries", [])
        if not entries:
            return
        now = datetime.now(timezone.utc).isoformat()
        client.table("tasks").upsert({
            "id": "master_profile",
            "job_url": "system://profile",
            "portal_family": "system",
            "mode": "system",
            "status": "SYSTEM",
            "profile_snapshot": {"entries": entries},
            "summary": "Master Candidate Profile",
            "updated_at": now
        }).execute()
        logger.info("Auto-seeded master_profile in Supabase: %d fields", len(entries))
    except Exception as e:
        logger.warning("Supabase seed failed: %s", e)


def _read_from_file_fallback(profile_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Emergency fallback: read entries from static file."""
    target = profile_path or DEFAULT_PROFILE_PATH
    if not target.exists():
        return []
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        return raw.get("entries", [])
    except Exception as e:
        logger.error("Failed to read profile fallback file: %s", e)
        return []


def get_raw_profile_entries(profile_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """
    Returns all profile fields as [{label, value, description}] from Supabase.
    Falls back to static file only if Supabase is unreachable.
    """
    try:
        client = _get_client()
        _seed_from_file_if_empty()
        res = client.table("tasks").select("profile_snapshot").eq("id", "master_profile").limit(1).execute()
        if res.data and res.data[0].get("profile_snapshot"):
            entries = res.data[0]["profile_snapshot"].get("entries", [])
            if entries:
                return entries
    except Exception as e:
        logger.warning("Supabase profile read failed, using file fallback: %s", e)

    return _read_from_file_fallback(profile_path)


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


