import os
from pathlib import Path
from dataclasses import dataclass

@dataclass
class EnrichmentConfig:
    base_dir: Path = Path(__file__).resolve().parent
    workspace_root: Path = Path(__file__).resolve().parent.parent
    
    # Supabase credentials
    supabase_url: str = os.environ.get("SUPABASE_URL", "https://pxvpyxgqfqucisffomzg.supabase.co")
    supabase_key: str = os.environ.get("SUPABASE_KEY", "YOUR_SUPABASE_PUBLISHABLE_KEY")
    
    # Browser / Scraper configs
    scout_cdp_port: int = int(os.environ.get("SCOUT_CDP_PORT", os.environ.get("SEARCH_CDP_PORT", "9224")))
    search_cdp_port: int = scout_cdp_port  # Backward compatibility
    timeout_seconds: int = 15

config = EnrichmentConfig()
