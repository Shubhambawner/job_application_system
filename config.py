import os
from pathlib import Path
from dataclasses import dataclass

@dataclass
class DashboardConfig:
    base_dir: Path = Path(__file__).resolve().parent
    workspace_root: Path = Path(__file__).resolve().parent.parent

    # Server settings
    host: str = os.environ.get("DASHBOARD_HOST", "0.0.0.0")
    port: int = int(os.environ.get("DASHBOARD_PORT", "8050"))

    # Supabase credentials
    supabase_url: str = os.environ.get("SUPABASE_URL", "https://pxvpyxgqfqucisffomzg.supabase.co")
    supabase_key: str = os.environ.get("SUPABASE_KEY", "YOUR_SUPABASE_PUBLISHABLE_KEY")

config = DashboardConfig()
