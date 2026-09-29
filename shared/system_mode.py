"""
Global System Mode Helper.
Provides access to global system mode (dev vs prod) stored in Supabase system_settings.
In dev mode: All systems execute identically, but Application Agent runs in test mode (no final submission).
In prod mode: Real applications are submitted.
"""

import os
import logging
from typing import Optional
from .supabase_client import SupabaseManager

logger = logging.getLogger("SystemMode")

DEFAULT_MODE = os.environ.get("SYSTEM_MODE", "dev").lower()


def get_global_system_mode() -> str:
    """Fetches the global mode ('dev' or 'prod') from Supabase, falling back to env/default."""
    try:
        mgr = SupabaseManager()
        client = mgr.get_client()
        res = client.table("system_settings").select("value").eq("key", "system_mode").execute()
        if res.data and len(res.data) > 0:
            val = res.data[0].get("value", "").lower()
            if val in ("dev", "prod"):
                return val
    except Exception as e:
        logger.debug("Failed to fetch system_mode from Supabase: %s. Using default.", e)
    return DEFAULT_MODE


def set_global_system_mode(mode: str) -> bool:
    """Updates the global mode ('dev' or 'prod') in Supabase."""
    mode_clean = mode.strip().lower()
    if mode_clean not in ("dev", "prod"):
        raise ValueError("Mode must be either 'dev' or 'prod'")

    try:
        mgr = SupabaseManager()
        client = mgr.get_client(use_service_role=True)
        client.table("system_settings").upsert({
            "key": "system_mode",
            "value": mode_clean,
            "description": "Global system operating mode: dev or prod"
        }).execute()
        logger.info("Updated global system mode to: %s", mode_clean)
        return True
    except Exception as e:
        logger.error("Failed to update system_mode in Supabase: %s", e)
        return False
