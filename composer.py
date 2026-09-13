"""
Cold Email Draft Composer.
Selects best matching pre-generated template based on keyword signals,
and hydrates parameters at runtime. LLM customization is explicitly disabled for now.
"""

from typing import Dict, Any, Optional
from .templates import match_template
from .template_store import template_store


class DraftComposer:
    """Composes high-conviction cold emails by populating pre-generated templates."""

    def __init__(self, enable_llm_customization: bool = False):
        # Explicitly disabled as per user instruction
        self.enable_llm_customization = enable_llm_customization

    def compose(
        self,
        job_title: str,
        company_name: str,
        recipient_name: str,
        recipient_headline: Optional[str] = None,
        jrd_text: Optional[str] = "",
        forced_template_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Populates a pre-generated (Supabase-backed, editable) template with candidate and job parameters.
        """
        templates = template_store.as_compose_map()

        # 1. Deterministic template selection
        template_id = forced_template_id
        if not template_id or template_id not in templates:
            template_id = match_template(
                job_title=job_title or "Software Engineer",
                jrd_text=jrd_text or "",
                recipient_headline=recipient_headline or "",
                templates=templates
            )

        template = templates[template_id]

        # 2. Extract parameters
        first_name = (recipient_name or "").strip().split()[0] if recipient_name else "there"
        clean_company = company_name or "your company"
        clean_title = job_title or "Software Engineer"

        format_vars = {
            "recipient_first_name": first_name,
            "company_name": clean_company,
            "job_title": clean_title
        }

        # 3. Hydrate template
        subject = template["subject"].format(**format_vars)
        body_html = template["body_html"].format(**format_vars)

        # 4. Architectural Hook for LLM customization (DISABLED for now)
        if self.enable_llm_customization:
            subject, body_html = self._customise_with_llm(subject, body_html, jrd_text)

        return {
            "template_id": template_id,
            "template_name": template["name"],
            "subject": subject,
            "body_html": body_html,
            "llm_customization_applied": self.enable_llm_customization
        }

    def _customise_with_llm(self, subject: str, body_html: str, jrd_text: str) -> tuple:
        """
        Architectural hook to further customize draft with an LLM.
        Disabled by default.
        """
        # Future implementation when enabled
        return subject, body_html
