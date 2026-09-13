"""
Template Store for Cold Outreach Templates.
Exposes pre-generated templates (with metadata) for read and edit via Supabase,
seeded from the in-code COLD_TEMPLATES defaults on first access.
"""

import logging
from typing import Dict, Any, List, Optional
from supabase import create_client, Client

from .config import config
from .templates import COLD_TEMPLATES

logger = logging.getLogger("ColdMailerTemplateStore")

EDITABLE_FIELDS = {"name", "keywords", "subject", "body_html", "is_active"}


class TemplateStore:
    """Reads and edits cold outreach templates, backed by Supabase with in-code defaults as seed data."""

    def __init__(self):
        self.supabase: Optional[Client] = None
        if config.supabase_url and config.supabase_key:
            try:
                self.supabase = create_client(config.supabase_url, config.supabase_key)
            except Exception as e:
                logger.warning("Supabase client init failed in TemplateStore: %s", e)
        self._ensure_seeded()

    def _ensure_seeded(self) -> None:
        """Seeds Supabase with the in-code default templates if the table is empty."""
        if not self.supabase:
            return
        try:
            res = self.supabase.table("cold_mail_templates").select("template_id").limit(1).execute()
            if res.data:
                return
            rows = [
                {
                    "template_id": t_id,
                    "name": t["name"],
                    "keywords": t["keywords"],
                    "subject": t["subject"],
                    "body_html": t["body_html"],
                    "is_active": True
                }
                for t_id, t in COLD_TEMPLATES.items()
            ]
            self.supabase.table("cold_mail_templates").insert(rows).execute()
            logger.info("Seeded %d default cold mail templates into Supabase", len(rows))
        except Exception as e:
            logger.warning("Template seed check/insert failed: %s", e)

    def list_templates(self) -> List[Dict[str, Any]]:
        """Returns all templates with metadata, for read-only listing or editing UIs."""
        if self.supabase:
            try:
                res = self.supabase.table("cold_mail_templates").select("*").order("template_id").execute()
                if res.data:
                    return res.data
            except Exception as e:
                logger.warning("Falling back to in-code templates, list failed: %s", e)

        return [
            {"template_id": t_id, "is_active": True, **t}
            for t_id, t in COLD_TEMPLATES.items()
        ]

    def get_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        """Fetches a single template by id."""
        if self.supabase:
            try:
                res = self.supabase.table("cold_mail_templates").select("*").eq("template_id", template_id).limit(1).execute()
                if res.data:
                    return res.data[0]
            except Exception as e:
                logger.warning("Falling back to in-code templates, get failed: %s", e)

        t = COLD_TEMPLATES.get(template_id)
        return {"template_id": template_id, "is_active": True, **t} if t else None

    def update_template(self, template_id: str, fields: Dict[str, Any]) -> Dict[str, Any]:
        """Edits a template's editable fields (name, keywords, subject, body_html, is_active)."""
        if not self.supabase:
            return {"status": "error", "message": "Supabase client unconfigured"}

        existing = self.get_template(template_id)
        if not existing:
            return {"status": "error", "message": f"Template '{template_id}' not found"}

        updates = {k: v for k, v in fields.items() if k in EDITABLE_FIELDS}
        if not updates:
            return {"status": "error", "message": "No editable fields provided"}

        try:
            self.supabase.table("cold_mail_templates").update(updates).eq("template_id", template_id).execute()
            return {"status": "success", "template": self.get_template(template_id)}
        except Exception as e:
            logger.error("Failed to update template %s: %s", template_id, e)
            return {"status": "error", "message": str(e)}

    def as_compose_map(self) -> Dict[str, Dict[str, Any]]:
        """Returns active templates keyed by id, in the shape DraftComposer/match_template expect."""
        return {
            t["template_id"]: t
            for t in self.list_templates()
            if t.get("is_active", True)
        }


template_store = TemplateStore()
