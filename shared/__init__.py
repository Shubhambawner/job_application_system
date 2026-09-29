"""
Shared utilities for Job Application System ecosystem.
Contains common services such as EmailService (handles both general email
fetching and OTP/activation-link extraction) used across both
job_application_agent and job_search_system.
"""

from .email_service import EmailService, DEFAULT_ENDPOINT, DEFAULT_TOKEN

__all__ = ["EmailService", "DEFAULT_ENDPOINT", "DEFAULT_TOKEN"]
