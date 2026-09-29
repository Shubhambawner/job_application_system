"""
Shared Supabase Client and DDL Execution Manager.
Uses the Personal Access Token (Management API) to execute DDL / SQL migrations,
and provides authenticated clients for table operations.
"""

import os
import re
import sys
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
import requests
from supabase import create_client, Client

logger = logging.getLogger("SupabaseManager")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

SHARED_DIR = Path(__file__).resolve().parent
TOKEN_FILE = SHARED_DIR / "supabase_db_connect.md"

DEFAULT_PROJECT_REF = "pxvpyxgqfqucisffomzg"
DEFAULT_SUPABASE_URL = f"https://{DEFAULT_PROJECT_REF}.supabase.co"


def load_management_token() -> str:
    """Loads the Supabase Personal Access Token from supabase_db_connect.md or env."""
    env_token = os.environ.get("SUPABASE_MANAGEMENT_TOKEN")
    if env_token:
        return env_token.strip()

    if TOKEN_FILE.exists():
        content = TOKEN_FILE.read_text(encoding="utf-8")
        match = re.search(r"token:\s*([a-zA-Z0-9_-]+)", content)
        if match:
            return match.group(1).strip()
    return ""


class SupabaseManager:
    """Manages Supabase project queries, DDL migrations, and table operations."""

    def __init__(self, project_ref: str = DEFAULT_PROJECT_REF, management_token: Optional[str] = None):
        self.project_ref = project_ref
        self.management_token = management_token or load_management_token()
        self._api_keys: Optional[Dict[str, str]] = None
        self._client: Optional[Client] = None

    def execute_sql(self, sql_query: str) -> Dict[str, Any]:
        """
        Executes arbitrary SQL queries or DDL migrations via the Supabase Management API.
        Does not require a direct postgres connection string or psql.
        """
        if not self.management_token:
            raise ValueError("No Supabase management token found. Check shared/supabase_db_connect.md")

        url = f"https://api.supabase.com/v1/projects/{self.project_ref}/database/query"
        headers = {
            "Authorization": f"Bearer {self.management_token}",
            "Content-Type": "application/json"
        }
        resp = requests.post(url, headers=headers, json={"query": sql_query}, timeout=30)
        
        if resp.status_code in (200, 201):
            try:
                return {"status": "success", "data": resp.json()}
            except Exception:
                return {"status": "success", "data": resp.text}
        else:
            return {
                "status": "error",
                "status_code": resp.status_code,
                "error": resp.text
            }

    def fetch_api_keys(self) -> Dict[str, str]:
        """Retrieves project API keys (anon, service_role, etc.) from Management API."""
        if self._api_keys:
            return self._api_keys

        if not self.management_token:
            return {}

        url = f"https://api.supabase.com/v1/projects/{self.project_ref}/api-keys"
        headers = {"Authorization": f"Bearer {self.management_token}"}
        resp = requests.get(url, headers=headers, timeout=15)
        if resp.status_code == 200:
            keys_list = resp.json()
            # Map by name/role
            keys = {}
            for item in keys_list:
                name = item.get("name") or item.get("tags") or "key"
                keys[name] = item.get("api_key")
            self._api_keys = keys
            return keys
        return {}

    def get_client(self, use_service_role: bool = False) -> Client:
        """Returns an authenticated supabase-py client."""
        keys = self.fetch_api_keys()
        key = None
        if use_service_role:
            key = keys.get("service_role")
        if not key:
            key = keys.get("anon") or os.environ.get("SUPABASE_KEY", "YOUR_SUPABASE_PUBLISHABLE_KEY")

        return create_client(DEFAULT_SUPABASE_URL, key)


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Supabase SQL / DDL Execution CLI")
    parser.add_argument("query", nargs="?", help="SQL query to execute against Supabase")
    parser.add_argument("--test", action="store_true", help="Test connection and list tables")
    args = parser.parse_args()

    mgr = SupabaseManager()

    if args.test or not args.query:
        print(f"Testing Supabase connection for project {DEFAULT_PROJECT_REF}...")
        res = mgr.execute_sql("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;")
        if res.get("status") == "success":
            tables = [row["table_name"] for row in res.get("data", [])]
            print(f"Connection Successful! Public tables ({len(tables)}):")
            for t in tables:
                print(f"  - {t}")
        else:
            print("Connection Failed:", res)
    else:
        res = mgr.execute_sql(args.query)
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
