"""
profile_loader.py — Candidate Profile I/O

Single source of truth is now the `candidate_profile` table in SQLite/Supabase.
On first run (empty table), auto-seeds from static/profile.json so no data is lost.
The static file is kept as a last-resort fallback and a human-readable snapshot.
"""
import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List

from src.db import JobDatabase

logger = logging.getLogger(__name__)

DEFAULT_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
DEFAULT_PROFILE_PATH = DEFAULT_STATIC_DIR / "profile.json"

_db: Optional[JobDatabase] = None


def _get_db() -> JobDatabase:
    global _db
    if _db is None:
        _db = JobDatabase()
    return _db


def _seed_from_file_if_empty(db: JobDatabase) -> None:
    """Auto-seeds the DB from static/profile.json if the table is empty."""
    existing = db.get_profile()
    if existing:
        return  # Already seeded
    if not DEFAULT_PROFILE_PATH.exists():
        return
    try:
        raw = json.loads(DEFAULT_PROFILE_PATH.read_text(encoding="utf-8"))
        entries = raw.get("entries", [])
        if entries:
            seeded = db.save_profile(entries)
            logger.info("Auto-seeded candidate_profile table from profile.json: %d fields", seeded)
    except Exception as e:
        logger.error("Failed to seed profile from static file: %s", e)


def load_candidate_profile(profile_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Loads candidate profile data from the DB into a clean key-value dictionary.
    Falls back to static/profile.json if the DB table is empty or inaccessible.
    profile_path arg is kept for backward compatibility but ignored when DB has data.
    """
    try:
        db = _get_db()
        _seed_from_file_if_empty(db)
        flat = db.get_profile_flat()
        if flat:
            # Ensure local resume path validity
            local_resume = DEFAULT_STATIC_DIR / "resume.pdf"
            if local_resume.exists():
                flat["resume_file_path"] = str(local_resume.resolve())
            return flat
    except Exception as e:
        logger.warning("DB profile read failed, falling back to file: %s", e)

    # ── File fallback ─────────────────────────────────────────────────────────
    target_path = profile_path or DEFAULT_PROFILE_PATH
    profile_data: Dict[str, Any] = {}
    if target_path.exists():
        try:
            raw = json.loads(target_path.read_text(encoding="utf-8"))
            for entry in raw.get("entries", []):
                label = entry.get("label")
                value = entry.get("value")
                if label:
                    profile_data[label] = value
        except Exception as e:
            logger.error("Failed to load candidate profile from %s: %s", target_path, e)

    local_resume = DEFAULT_STATIC_DIR / "resume.pdf"
    if local_resume.exists():
        profile_data["resume_file_path"] = str(local_resume.resolve())

    return profile_data


def get_raw_profile_json(profile_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Returns the complete profile as the standard {entries: [{label, value, description}]} structure.
    Reads from DB (single source of truth); falls back to static file.
    """
    try:
        db = _get_db()
        _seed_from_file_if_empty(db)
        entries = db.get_profile()
        if entries:
            return {"entries": entries}
    except Exception as e:
        logger.warning("DB profile read failed for raw JSON, falling back to file: %s", e)

    target_path = profile_path or DEFAULT_PROFILE_PATH
    if not target_path.exists():
        return {"entries": []}
    try:
        return json.loads(target_path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error("Error reading raw profile: %s", e)
        return {"entries": []}


def save_candidate_profile(
    updated_entries: List[Dict[str, Any]],
    profile_path: Optional[Path] = None
) -> None:
    """
    Persists updated entries list.
    Primary: upserts into DB candidate_profile table.
    Also writes a snapshot to static/profile.json as a human-readable backup.
    """
    # ── Write to DB ───────────────────────────────────────────────────────────
    try:
        db = _get_db()
        saved = db.save_profile(updated_entries)
        logger.info("Saved %d profile fields to DB candidate_profile table", saved)
    except Exception as e:
        logger.error("Failed to save profile to DB: %s", e)

    # ── Write snapshot to static file ─────────────────────────────────────────
    try:
        target_path = profile_path or DEFAULT_PROFILE_PATH
        existing_raw = {}
        if target_path.exists():
            try:
                existing_raw = json.loads(target_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        existing_raw["entries"] = updated_entries
        target_path.write_text(json.dumps(existing_raw, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.info("Wrote profile snapshot to %s", target_path)
    except Exception as e:
        logger.warning("Could not write profile snapshot to static file: %s", e)
