"""
Shared Ecosystem Configuration Loader.
Loads environment variables from shared/.env and root .env.
Provides helper accessors for deployment IDs and credentials.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Search locations for .env files
_current_dir = Path(__file__).resolve().parent
_root_dir = _current_dir.parent

# Load shared/.env first, then root .env (override=False preserves explicit environment)
if (_current_dir / ".env").exists():
    load_dotenv(_current_dir / ".env", override=False)

if (_root_dir / ".env").exists():
    load_dotenv(_root_dir / ".env", override=False)


def get_gmail_read_deployment_id() -> str:
    """Returns the Apps Script deployment ID for reading emails and OTPs."""
    return os.getenv(
        "GMAIL_READ_DEPLOYMENT_ID",
        "YOUR_GMAIL_READ_DEPLOYMENT_ID"
    )


def get_gmail_draft_deployment_id() -> str:
    """Returns the Apps Script deployment ID for creating Gmail cold outreach drafts."""
    return os.getenv(
        "GMAIL_DRAFT_DEPLOYMENT_ID",
        "YOUR_GMAIL_DRAFT_DEPLOYMENT_ID"
    )


def get_resume_customizer_deployment_id() -> str:
    """Returns the Apps Script / MCP deployment ID for Google Docs resume bracket tailoring."""
    return os.getenv(
        "RESUME_CUSTOMIZER_DEPLOYMENT_ID",
        "YOUR_RESUME_CUSTOMIZER_DEPLOYMENT_ID"
    )


def get_redis_url() -> str:
    """Returns the Redis connection URL."""
    return os.getenv(
        "REDIS_URL",
        "rediss://default:YOUR_REDIS_PASSWORD@sensible-kit-158153.upstash.io:6379"
    )

