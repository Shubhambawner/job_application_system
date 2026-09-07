import os
from pathlib import Path
from dataclasses import dataclass

@dataclass
class ColdMailerConfig:
    base_dir: Path = Path(__file__).resolve().parent
    workspace_root: Path = Path(__file__).resolve().parent.parent

    # Supabase credentials
    supabase_url: str = os.environ.get("SUPABASE_URL", "https://pxvpyxgqfqucisffomzg.supabase.co")
    supabase_key: str = os.environ.get("SUPABASE_KEY", "YOUR_SUPABASE_PUBLISHABLE_KEY")

    # Apps Script endpoint (or local abstraction)
    appscript_url: str = os.environ.get("GMAIL_DRAFT_DEPLOYMENT_URL", "")
    appscript_token: str = os.environ.get("GMAIL_AUTH_TOKEN", "YOUR_AUTH_TOKEN")

config = ColdMailerConfig()
