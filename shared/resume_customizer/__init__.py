"""
Google Docs Resume Customizer Package for Job Application System.
Re-uses the exact Google Docs template customization and PDF export workflow
from the Claude skill: copy_template_replace_text_bulk.

Configurable via RESUME_CUSTOMIZER_DEPLOYMENT_ID in .env.
"""

from .client import (
    ResumeCustomizerClient,
    resolve_customizer_endpoint,
    DEFAULT_AUTH_TOKEN,
    BASE_MACRO_URL,
)

__all__ = [
    "ResumeCustomizerClient",
    "resolve_customizer_endpoint",
    "DEFAULT_AUTH_TOKEN",
    "BASE_MACRO_URL",
]
