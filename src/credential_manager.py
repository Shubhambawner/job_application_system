import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

CREDENTIALS_FILE = Path(__file__).resolve().parent.parent / "credentials" / "portal_accounts.json"


class CredentialManager:
    """Manages portal login credentials, tracking accounts and reusing standard master passwords."""

    def __init__(self, filepath: Path = CREDENTIALS_FILE):
        self.filepath = filepath
        self.data = self._load()

    def _load(self) -> Dict[str, Any]:
        if not self.filepath.exists():
            return {
                "_note": "Credentials Registry for Job Portals",
                "master_password_pattern": "YOUR_MASTER_PASSWORD",
                "accounts": {}
            }
        try:
            return json.loads(self.filepath.read_text(encoding="utf-8"))
        except Exception as e:
            logger.error("Failed to load credentials from %s: %s", self.filepath, e)
            return {"master_password_pattern": "YOUR_MASTER_PASSWORD", "accounts": {}}

    def _save(self) -> None:
        self.filepath.parent.mkdir(parents=True, exist_ok=True)
        self.filepath.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    @property
    def master_password(self) -> str:
        return self.data.get("master_password_pattern", "YOUR_MASTER_PASSWORD")

    def get_credentials(self, domain_or_portal: str) -> Optional[Dict[str, str]]:
        """Retrieve stored credentials for a domain or portal."""
        return self.data.get("accounts", {}).get(domain_or_portal)

    def save_credentials(
        self,
        domain_or_portal: str,
        username: str,
        password: Optional[str] = None,
        notes: str = ""
    ) -> Dict[str, str]:
        """Save or update credentials for a domain or portal."""
        if not password:
            password = self.master_password

        record = {
            "username": username,
            "password": password,
            "notes": notes
        }
        if "accounts" not in self.data:
            self.data["accounts"] = {}
        self.data["accounts"][domain_or_portal] = record
        self._save()
        logger.info("Saved credentials for portal: %s (username: %s)", domain_or_portal, username)
        return record
