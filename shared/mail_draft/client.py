"""
Mail Draft Generator Client Package.
Interacts with the Google Apps Script Web App (GmailDraftService)
to create real draft emails in Gmail with rich HTML and resume attachments.
"""

import argparse
import base64
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Dict, Any, List, Optional
from urllib.parse import urlencode
import requests

from shared.config import get_gmail_draft_deployment_id

logger = logging.getLogger("MailDraftGenerator")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

BASE_MACRO_URL = "https://script.google.com/macros/s"
DEFAULT_AUTH_TOKEN = os.getenv("GMAIL_DRAFT_AUTH_TOKEN", "YOUR_AUTH_TOKEN")


def resolve_draft_endpoint(deployment_id_or_url: Optional[str] = None) -> str:
    """
    Resolves a deployment ID or URL into a full Apps Script execution URL.
    """
    target = deployment_id_or_url or get_gmail_draft_deployment_id()
    if not target:
        return ""
    if target.startswith("http://") or target.startswith("https://"):
        return target
    clean_id = target.strip()
    return f"{BASE_MACRO_URL}/{clean_id}/exec"


class MailDraftGenerator:
    """
    Automated Gmail draft generator.
    Creates real draft emails directly in Gmail via Google Apps Script Web App.
    If offline or unconfigured, gracefully falls back to local draft persistence.
    """

    def __init__(
        self,
        deployment_id_or_url: Optional[str] = None,
        auth_token: Optional[str] = None,
        storage_dir: Optional[Path] = None
    ):
        self.endpoint_url = resolve_draft_endpoint(deployment_id_or_url)
        self.auth_token = auth_token or DEFAULT_AUTH_TOKEN
        self.storage_dir = storage_dir or (Path(__file__).resolve().parent.parent.parent / "job_cold_mailer_agent" / "data_storage" / "drafts")
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def set_deployment_id(self, deployment_id_or_url: str):
        """Allows dynamically switching the Apps Script deployment target."""
        self.endpoint_url = resolve_draft_endpoint(deployment_id_or_url)
        logger.info("Updated mail draft endpoint to: %s", self.endpoint_url)

    def is_live_configured(self) -> bool:
        """Returns True if a live Google Apps Script endpoint is configured."""
        return bool(self.endpoint_url and self.endpoint_url.startswith("http"))

    def create_draft(
        self,
        to_email: str,
        subject: str,
        body_html: str,
        body_plain: Optional[str] = None,
        attachment_path: Optional[str] = None,
        attachment_url: Optional[str] = None,
        attachment_filename: Optional[str] = "Resume_Shubham_Bawner.pdf",
        cc: Optional[str] = None,
        bcc: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Creates a Gmail draft email with HTML formatting and optional resume attachment.
        """
        if not to_email or not subject:
            raise ValueError("Recipient 'to_email' and 'subject' are mandatory.")

        # Prepare attachments payload
        attachments = []
        if attachment_url:
            attachments.append({
                "url": attachment_url,
                "filename": attachment_filename or "Resume.pdf"
            })
        elif attachment_path and os.path.exists(attachment_path):
            try:
                with open(attachment_path, "rb") as f:
                    file_b64 = base64.b64encode(f.read()).decode("utf-8")
                attachments.append({
                    "data": file_b64,
                    "filename": attachment_filename or os.path.basename(attachment_path),
                    "mime_type": "application/pdf"
                })
            except Exception as e:
                logger.warning("Could not read local attachment %s: %s", attachment_path, e)

        # 1. Attempt Live Apps Script Execution
        if self.is_live_configured():
            payload = {
                "token": self.auth_token,
                "action": "create_draft",
                "to": to_email,
                "subject": subject,
                "body_html": body_html,
                "body_plain": body_plain or "",
                "cc": cc or "",
                "bcc": bcc or "",
                "attachments": attachments,
                "metadata": metadata or {}
            }

            try:
                logger.info("Calling Apps Script at %s to create draft for '%s'", self.endpoint_url, to_email)
                # Google Apps Script web apps return 302 redirects to googleusercontent
                resp = requests.post(
                    self.endpoint_url,
                    json=payload,
                    timeout=20,
                    allow_redirects=True,
                    headers={"Content-Type": "application/json"}
                )

                if resp.status_code == 200:
                    try:
                        res_json = resp.json()
                        if res_json.get("status") == "success":
                            real_draft_id = res_json.get("draft_id") or res_json.get("draftId")
                            logger.info("Gmail draft created successfully: Draft ID = %s", real_draft_id)
                            return {
                                "status": "success",
                                "mode": "live_appscript",
                                "draft_id": real_draft_id,
                                "to": to_email,
                                "subject": subject,
                                "timestamp": res_json.get("timestamp") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                "raw_response": res_json
                            }
                        else:
                            logger.warning("Apps Script reported error: %s. Falling back to local draft.", res_json.get("message"))
                    except Exception as parse_err:
                        logger.warning("Failed to parse Apps Script response JSON: %s. Body: %s", parse_err, resp.text[:200])
                else:
                    logger.warning("Apps Script returned HTTP status %d. Falling back to local draft.", resp.status_code)

            except Exception as req_err:
                logger.warning("Apps Script network request failed: %s. Falling back to local draft.", req_err)

        # 2. Local Fallback Persistence
        logger.info("Operating in local draft mode for: %s", to_email)
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        sanitized_email = "".join(c if c.isalnum() else "_" for c in to_email)
        draft_id = f"local_draft_{sanitized_email}_{timestamp}"
        draft_file = self.storage_dir / f"{draft_id}.json"

        local_draft_data = {
            "draft_id": draft_id,
            "mode": "local_fallback",
            "to": to_email,
            "subject": subject,
            "body_html": body_html,
            "body_plain": body_plain,
            "cc": cc,
            "bcc": bcc,
            "has_attachment": bool(attachments),
            "attachment_filename": attachment_filename if attachments else None,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "metadata": metadata or {}
        }

        try:
            draft_file.write_text(json.dumps(local_draft_data, indent=2, ensure_ascii=False), encoding="utf-8")
            logger.info("Saved local draft to: %s", draft_file)
        except Exception as e:
            logger.error("Failed to write local draft file: %s", e)

        return {
            "status": "success",
            "mode": "local_fallback",
            "draft_id": draft_id,
            "local_file": str(draft_file),
            "to": to_email,
            "subject": subject,
            "created_at": local_draft_data["created_at"]
        }


def main():
    parser = argparse.ArgumentParser(description="Gmail Cold Outreach Draft Generator CLI")
    parser.add_argument("--to", required=True, help="Recipient email address")
    parser.add_argument("--subject", required=True, help="Email subject line")
    parser.add_argument("--body-html", help="HTML body string")
    parser.add_argument("--body-file", help="Path to text or HTML file for email body")
    parser.add_argument("--attachment", help="Path to PDF attachment")
    parser.add_argument("--id", help="Apps Script deployment ID or URL override")
    args = parser.parse_args()

    body = args.body_html
    if not body and args.body_file:
        body = Path(args.body_file).read_text(encoding="utf-8")
    if not body:
        body = "<p>Hi,</p><p>I am reaching out regarding engineering opportunities at your company.</p><p>Best regards,<br>Shubham</p>"

    generator = MailDraftGenerator(deployment_id_or_url=args.id)
    res = generator.create_draft(
        to_email=args.to,
        subject=args.subject,
        body_html=body,
        attachment_path=args.attachment
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
