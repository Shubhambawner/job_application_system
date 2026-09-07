import os
from pathlib import Path
from dotenv import load_dotenv

current_dir = Path(__file__).resolve().parent
load_dotenv(current_dir / ".env")
load_dotenv(current_dir.parent / ".env")
load_dotenv(current_dir.parent / "job_application_agent" / ".env")


class FilterAgentConfig:
    def __init__(self):
        self.base_dir: Path = current_dir
        self.data_storage_dir: Path = self.base_dir / "data_storage"
        self.data_storage_dir.mkdir(parents=True, exist_ok=True)

        # Reference data files
        self.master_companies_csv: Path = self.base_dir / "master_companies_35lpa_upper_bound.csv"
        self.crunchbase_csv: Path = self.base_dir / "crunchbase_3M_consolidated - crunchbase_output.csv"
        self.bad_companies_md: Path = self.base_dir / "bad_companies.md"
        self.cache_file: Path = self.data_storage_dir / "discovered_companies.json"

        # Filtering criteria thresholds
        self.max_yoe: float = float(os.getenv("FILTER_MAX_YOE", "3.0"))
        self.min_compensation_lpa: float = float(os.getenv("FILTER_MIN_COMPENSATION_LPA", "20.0"))

        # Supabase
        self.supabase_url: str = os.getenv("SUPABASE_URL", "https://pxvpyxgqfqucisffomzg.supabase.co")
        self.supabase_key: str = (
            os.getenv("SUPABASE_SERVICE_ROLE_KEY")
            or os.getenv("SUPABASE_KEY")
            or "YOUR_SUPABASE_PUBLISHABLE_KEY"
        )


config = FilterAgentConfig()
