"""
Unified Autonomous Email & Verification Service Client Package.
All email-fetching, OTP-extraction, and activation-link resolution for the entire
Job Application System is consolidated here.

Configurable via GMAIL_READ_DEPLOYMENT_ID in .env.
"""

import argparse
import json
import logging
import os
import re
import sys
import urllib.request
import urllib.error
import urllib.parse
from typing import List, Dict, Any, Optional

from shared.config import get_gmail_read_deployment_id

logger = logging.getLogger(__name__)

BASE_MACRO_URL = "https://script.google.com/macros/s"

# Known deployment ID aliases
DEPLOYMENT_REGISTRY: Dict[str, str] = {
    "v1": "YOUR_GMAIL_READ_DEPLOYMENT_ID_V1",
    "v2": "YOUR_GMAIL_READ_DEPLOYMENT_ID_V2",
    "v3": "YOUR_GMAIL_READ_DEPLOYMENT_ID",
}

DEFAULT_TOKEN = os.getenv("GMAIL_READ_BEARER_TOKEN", "YOUR_BEARER_TOKEN")


def resolve_endpoint_url(deployment_id_or_url: Optional[str] = None) -> str:
    """
    Resolves a raw deployment ID, version alias ('v1', 'v2', 'v3'), or full URL into a valid endpoint URL.
    """
    target = deployment_id_or_url or get_gmail_read_deployment_id()
    if not target:
        target = DEPLOYMENT_REGISTRY.get("v3")

    # If it is a known version alias, look it up in registry
    if target in DEPLOYMENT_REGISTRY:
        target = DEPLOYMENT_REGISTRY[target]

    # If already a full URL, return directly
    if target.startswith("http://") or target.startswith("https://"):
        return target

    # Otherwise treat as raw deployment ID and construct canonical execution URL
    clean_id = target.strip()
    return f"{BASE_MACRO_URL}/{clean_id}/exec"


def extract_otp_from_text(text: str) -> Optional[str]:
    """
    Extracts verification PIN / OTP code from email text.
    Handles explicit verification codes, security phrases, and 4-8 digit patterns.
    """
    if not text:
        return None

    # Pattern 1: Explicit keyword preceding code
    patterns = [
        r'(?:verification|security|confirmation|one-time|otp|passcode|pin|code)\s*(?:is|:|-)?\s*([0-9]{4,8})\b',
        r'\b([0-9]{6})\b',
        r'\b([0-9]{4})\b',
        r'\b([0-9]{5})\b',
        r'\b([0-9]{8})\b',
    ]

    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            code = m.group(1).strip()
            # Exclude obvious year strings
            if code in ["2024", "2025", "2026", "2027"]:
                continue
            return code

    return None


def extract_activation_links(text: str) -> List[str]:
    """Extracts candidate activation or email verification links from email content."""
    if not text:
        return []

    url_pattern = r'https?://[^\s<>"\')]+'
    raw_urls = re.findall(url_pattern, text)
    
    keywords = [
        'verify', 'activate', 'confirm', 'validation', 'token',
        'auth', 'registration', 'signup', 'workday', 'icims', 'greenhouse', 'lever'
    ]

    candidate_links = []
    for u in raw_urls:
        u_lower = u.lower()
        if any(kw in u_lower for kw in keywords):
            candidate_links.append(u)

    return candidate_links or raw_urls


class UnifiedEmailService:
    """
    Consolidated Email & OTP extraction service.
    Directly interfaces with Google Apps Script Web App JSON-RPC protocol.
    """

    def __init__(self, deployment_id_or_url: Optional[str] = None, token: Optional[str] = None):
        self.endpoint_url = resolve_endpoint_url(deployment_id_or_url)
        self.token = token or DEFAULT_TOKEN

    def set_deployment_id(self, deployment_id_or_url: str):
        """Dynamically switches deployment ID or version alias."""
        self.endpoint_url = resolve_endpoint_url(deployment_id_or_url)
        logger.info("Updated email service endpoint to: %s", self.endpoint_url)

    def fetch_recent_emails(
        self,
        seconds: int = 180,
        deployment_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Executes tools/call on Apps Script with get_recent_emails.
        """
        url = resolve_endpoint_url(deployment_id) if deployment_id else self.endpoint_url

        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "get_recent_emails",
                "arguments": {
                    "seconds": seconds
                }
            }
        }

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.token}"
            }
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                res_raw = resp.read().decode("utf-8")
                res_json = json.loads(res_raw)

                if "error" in res_json:
                    logger.error("Apps Script RPC error: %s", res_json["error"])
                    return []

                content_items = res_json.get("result", {}).get("content", [])
                for item in content_items:
                    if item.get("type") == "text":
                        return json.loads(item.get("text", "[]"))

                return []
        except Exception as e:
            logger.error("Failed to query Apps Script endpoint at %s: %s", url, e)
            return []

    def get_latest_otp(
        self,
        seconds: int = 180,
        keywords: Optional[List[str]] = None,
        deployment_id: Optional[str] = None
    ) -> Optional[str]:
        """
        Fetches recent emails, filters by sender/subject/body keywords,
        and extracts the OTP.
        """
        emails = self.fetch_recent_emails(seconds=seconds, deployment_id=deployment_id)
        if not emails:
            return None

        kw_list = [k.lower() for k in (keywords or [])]

        for email in emails:
            sender = email.get("sender", "").lower()
            subject = email.get("subject", "").lower()
            body = email.get("body", "")

            # Keyword match
            if kw_list:
                full_text = f"{sender} {subject} {body}".lower()
                if not any(kw in full_text for kw in kw_list):
                    continue

            otp = extract_otp_from_text(f"{subject}\n{body}")
            if otp:
                logger.info("Found OTP: %s from sender: %s", otp, sender)
                return otp

        return None

    def get_latest_activation_url(
        self,
        seconds: int = 180,
        keywords: Optional[List[str]] = None,
        deployment_id: Optional[str] = None
    ) -> Optional[str]:
        """
        Fetches recent emails, extracts activation / confirmation link.
        """
        emails = self.fetch_recent_emails(seconds=seconds, deployment_id=deployment_id)
        if not emails:
            return None

        kw_list = [k.lower() for k in (keywords or [])]

        for email in emails:
            sender = email.get("sender", "").lower()
            subject = email.get("subject", "").lower()
            body = email.get("body", "")

            if kw_list:
                full_text = f"{sender} {subject} {body}".lower()
                if not any(kw in full_text for kw in kw_list):
                    continue

            links = extract_activation_links(body)
            if links:
                logger.info("Found activation link: %s", links[0])
                return links[0]

        return None


# Global Singleton Instance
email_service = UnifiedEmailService()
EmailService = UnifiedEmailService


# Convenience module-level functions
def get_recent_emails(seconds: int = 180, deployment_id: Optional[str] = None) -> List[Dict[str, Any]]:
    return email_service.fetch_recent_emails(seconds=seconds, deployment_id=deployment_id)


def get_latest_otp(seconds: int = 180, keywords: Optional[List[str]] = None, deployment_id: Optional[str] = None) -> Optional[str]:
    return email_service.get_latest_otp(seconds=seconds, keywords=keywords, deployment_id=deployment_id)


def get_latest_activation_url(seconds: int = 180, keywords: Optional[List[str]] = None, deployment_id: Optional[str] = None) -> Optional[str]:
    return email_service.get_latest_activation_url(seconds=seconds, keywords=keywords, deployment_id=deployment_id)


def main():
    parser = argparse.ArgumentParser(description="Unified Email & Verification CLI")
    parser.add_argument("--seconds", type=int, default=180, help="Lookback window in seconds (default: 180)")
    parser.add_argument("--otp", action="store_true", help="Extract numeric OTP from latest verification email")
    parser.add_argument("--link", action="store_true", help="Extract activation link from latest email")
    parser.add_argument("--latest", action="store_true", help="Print latest email subject and snippet")
    parser.add_argument("--keywords", nargs="+", help="Keywords to filter emails by")
    parser.add_argument("--id", type=str, help="Apps Script deployment ID or alias ('v1', 'v2', 'v3')")
    args = parser.parse_args()

    svc = UnifiedEmailService(deployment_id_or_url=args.id)

    if args.otp:
        code = svc.get_latest_otp(seconds=args.seconds, keywords=args.keywords)
        if code:
            print(f"OTP: {code}")
        else:
            print("No OTP found.")
    elif args.link:
        url = svc.get_latest_activation_url(seconds=args.seconds, keywords=args.keywords)
        if url:
            print(f"Activation URL: {url}")
        else:
            print("No activation link found.")
    else:
        emails = svc.fetch_recent_emails(seconds=args.seconds)
        print(f"Fetched {len(emails)} emails:")
        for em in emails:
            print(f"- [{em.get('date')}] From: {em.get('sender')} | Subject: {em.get('subject')}")


if __name__ == "__main__":
    main()
