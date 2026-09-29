"""
Mail Draft Generation Package for Job Application System.
Configurable via GMAIL_DRAFT_DEPLOYMENT_ID in .env.
"""

from .client import (
    MailDraftGenerator,
    resolve_draft_endpoint,
    DEFAULT_AUTH_TOKEN,
    BASE_MACRO_URL,
    main,
)

__all__ = [
    "MailDraftGenerator",
    "resolve_draft_endpoint",
    "DEFAULT_AUTH_TOKEN",
    "BASE_MACRO_URL",
    "main",
]
