"""
Unified Email & Verification Service Package.
Configurable via GMAIL_READ_DEPLOYMENT_ID in .env.
"""

from .client import (
    UnifiedEmailService,
    EmailService,
    email_service,
    resolve_endpoint_url,
    get_recent_emails,
    get_latest_otp,
    get_latest_activation_url,
    extract_otp_from_text,
    extract_activation_links,
    DEFAULT_TOKEN,
    BASE_MACRO_URL,
    DEPLOYMENT_REGISTRY,
    main,
)

DEFAULT_ENDPOINT = resolve_endpoint_url()

__all__ = [
    "UnifiedEmailService",
    "EmailService",
    "email_service",
    "resolve_endpoint_url",
    "DEFAULT_ENDPOINT",
    "get_recent_emails",
    "get_latest_otp",
    "get_latest_activation_url",
    "extract_otp_from_text",
    "extract_activation_links",
    "DEFAULT_TOKEN",
    "BASE_MACRO_URL",
    "DEPLOYMENT_REGISTRY",
    "main",
]
