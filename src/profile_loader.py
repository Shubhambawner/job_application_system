import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

DEFAULT_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def load_candidate_profile(
    base_profile_path: Optional[Path] = None,
    extended_profile_path: Optional[Path] = None
) -> Dict[str, Any]:
    """
    Loads candidate profile data from JSON registries into a clean key-value dictionary.
    Dynamic: Can be called with custom file paths or customized data from upstream agents.
    """
    if base_profile_path is None:
        base_profile_path = DEFAULT_STATIC_DIR / "profile.json"
    if extended_profile_path is None:
        extended_profile_path = DEFAULT_STATIC_DIR / "profile-extended.json"

    profile_data: Dict[str, Any] = {}

    # Load base profile
    if base_profile_path.exists():
        try:
            raw = json.loads(base_profile_path.read_text(encoding="utf-8"))
            for entry in raw.get("entries", []):
                label = entry.get("label")
                value = entry.get("value")
                if label:
                    profile_data[label] = value
        except Exception as e:
            logger.error("Failed to load base profile from %s: %s", base_profile_path, e)

    # Merge extended profile
    if extended_profile_path.exists():
        try:
            raw_ext = json.loads(extended_profile_path.read_text(encoding="utf-8"))
            for entry in raw_ext.get("entries", []):
                label = entry.get("label")
                value = entry.get("value")
                if label:
                    profile_data[label] = value
        except Exception as e:
            logger.error("Failed to load extended profile from %s: %s", extended_profile_path, e)

    # Ensure local resume path validity
    local_resume = DEFAULT_STATIC_DIR / "resume.pdf"
    if local_resume.exists():
        profile_data["resume_file_path"] = str(local_resume.resolve())


    return profile_data
