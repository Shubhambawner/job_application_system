"""
Cold Email Draft Composer.
Selects best matching template and hydrates personalized subject and HTML body.
"""

from typing import Dict, Any, Optional
from .templates import COLD_TEMPLATES


class DraftComposer:
    """Composes high-conviction personalized cold emails."""

    @staticmethod
    def compose(
        job_title: str,
        company_name: str,
        recipient_name: str,
        recipient_headline: Optional[str] = None,
        jrd_text: Optional[str] = "",
        archetype: Optional[str] = None
    ) -> Dict[str, str]:
        """
        Hydrates template matching role archetype or recipient role.
        """
        # Determine archetype
        chosen_archetype = archetype
        if not chosen_archetype:
            title_lower = (job_title or "").lower()
            jrd_lower = (jrd_text or "").lower()
            if any(k in title_lower or k in jrd_lower for k in ["genai", "ai ", "agent", "llm"]):
                chosen_archetype = "GenAI"
            elif any(k in title_lower for k in ["frontend", "full stack", "fullstack"]):
                chosen_archetype = "FullStack"
            else:
                chosen_archetype = "BE"

        # Check if recipient is a Founder / CEO / CTO
        headline_lower = (recipient_headline or "").lower()
        if any(h in headline_lower for h in ["founder", "co-founder", "ceo", "cto", "vp of engineering"]):
            chosen_archetype = "Founder"

        template = COLD_TEMPLATES.get(chosen_archetype, COLD_TEMPLATES["BE"])

        first_name = (recipient_name or "").strip().split()[0] if recipient_name else "there"
        clean_company = company_name or "your company"
        clean_title = job_title or "Software Engineer"

        format_vars = {
            "recipient_first_name": first_name,
            "company_name": clean_company,
            "job_title": clean_title
        }

        subject = template["subject"].format(**format_vars)
        body_html = template["body_html"].format(**format_vars)

        return {
            "archetype": chosen_archetype,
            "subject": subject,
            "body_html": body_html
        }
