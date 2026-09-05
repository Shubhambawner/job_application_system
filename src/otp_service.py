import logging
import re
from typing import List, Dict, Any, Optional

from .email_service import EmailService, DEFAULT_ENDPOINT, DEFAULT_TOKEN

logger = logging.getLogger(__name__)


class OTPService(EmailService):
    """
    Backward-compatible subclass of EmailService.
    Provides convenience regex helpers (get_latest_otp, get_latest_activation_url)
    while inheriting the robust raw email fetching logic from EmailService.
    """

    def __init__(
        self,
        endpoint: str = DEFAULT_ENDPOINT,
        bearer_token: Optional[str] = DEFAULT_TOKEN
    ):
        super().__init__(endpoint=endpoint, bearer_token=bearer_token)

    def get_latest_otp(self, keywords: Optional[List[str]] = None, seconds: int = 180) -> Optional[str]:
        """
        Extract the latest numeric OTP or security code from incoming emails.
        Keywords can be e.g. ['Workday', 'Verification', 'Security code', 'Confirm'].
        """
        emails = self.fetch_recent_emails(seconds=seconds)
        if not emails:
            logger.info("No emails received in the last %d seconds.", seconds)
            return None

        candidate_emails = []
        for em in emails:
            subject = em.get("subject", "").lower()
            sender = em.get("from", "").lower()
            body = em.get("plainBody", "") or em.get("htmlBody", "")

            if keywords:
                matches_keyword = any(
                    kw.lower() in subject or kw.lower() in sender or kw.lower() in body.lower()
                    for kw in keywords
                )
                if matches_keyword:
                    candidate_emails.append(em)
            else:
                candidate_emails.append(em)

        target_pool = candidate_emails if candidate_emails else emails

        otp_patterns = [
            r"(?:code|otp|passcode|pin|verification)\s*(?:is|:)?\s*([0-9]{4,8})\b",
            r"\b([0-9]{6})\b",  # Standard 6-digit OTP
            r"\b([0-9]{4})\b",  # Standard 4-digit OTP
            r"\b([0-9]{8})\b",  # 8-digit code
        ]

        for em in target_pool:
            text = (em.get("plainBody") or "") + "\n" + (em.get("subject") or "")
            for pattern in otp_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    code = match.group(1)
                    logger.info("Detected OTP '%s' in email '%s'", code, em.get("subject"))
                    return code

        return None

    def get_latest_activation_url(self, keywords: Optional[List[str]] = None, seconds: int = 180) -> Optional[str]:
        """
        Extract account activation or email verification links from incoming emails.
        Particularly common in Workday (e.g. https://...myworkdayjobs.com/.../activate/...).
        """
        emails = self.fetch_recent_emails(seconds=seconds)
        if not emails:
            return None

        for em in emails:
            text = (em.get("plainBody") or "") + "\n" + (em.get("htmlBody") or "")
            match = re.search(r"(https?://[^\s\"'>]+/activate/[^\s\"'>]+)", text)
            if match:
                url = match.group(1).strip()
                logger.info("Detected activation link in email: %s", url)
                return url
        return None
