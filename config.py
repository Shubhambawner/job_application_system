import os
from pathlib import Path
from dotenv import load_dotenv

# Load env variables from root or current folder
current_dir = Path(__file__).resolve().parent
load_dotenv(current_dir / ".env")
load_dotenv(current_dir.parent / ".env")
load_dotenv(current_dir.parent / "job_application_agent" / ".env")


class SearchSystemConfig:
    def __init__(self):
        self.base_dir: Path = current_dir

        # Chrome CDP ports & profile directories
        self.search_cdp_port: int = int(os.getenv("SEARCH_BROWSER_CDP_PORT", os.getenv("SEARCH_CDP_PORT", "9223")))
        self.search_browser_profile: Path = Path(
            os.getenv("JOB_SEARCH_BROWSER_PROFILE", str(self.base_dir.parent / "job_application_agent" / ".browser_profile_search"))
        ).resolve()

        # Supabase
        self.supabase_url: str = os.getenv("SUPABASE_URL", "https://pxvpyxgqfqucisffomzg.supabase.co")
        self.supabase_key: str = os.getenv("SUPABASE_KEY", "YOUR_SUPABASE_PUBLISHABLE_KEY")

        # Cloudflare R2 / S3
        self.s3_endpoint: str = os.getenv("CLFR_ENDPOINTS_FOR_S3", "https://b7ea933749718380a94e3f5d54edbfc5.r2.cloudflarestorage.com")
        self.s3_access_key: str = os.getenv("CLFR_ACCESS_KEY_ID", "YOUR_CLFR_ACCESS_KEY_ID")
        self.s3_secret_key: str = os.getenv("CLFR_SECRET_ACCESS_KEY", "YOUR_CLFR_SECRET_ACCESS_KEY")
        self.s3_bucket: str = os.getenv("CLFR_BUCKET_NAME", "default-bucket")
        self.s3_pub_base_url: str = os.getenv("CLFR_PUB_BASE_URL", "https://pub-8accd4b8b74246628454e2f205c3e588.r2.dev")


config = SearchSystemConfig()
