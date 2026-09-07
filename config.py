import os
from pathlib import Path
from dataclasses import dataclass

@dataclass
class ResumeTailorConfig:
    base_dir: Path = Path(__file__).resolve().parent
    workspace_root: Path = Path(__file__).resolve().parent.parent
    output_dir: Path = base_dir / "data_storage" / "tailored_resumes"

    # Supabase credentials
    supabase_url: str = os.environ.get("SUPABASE_URL", "https://pxvpyxgqfqucisffomzg.supabase.co")
    supabase_key: str = os.environ.get("SUPABASE_KEY", "YOUR_SUPABASE_PUBLISHABLE_KEY")

    # Cloudflare S3 credentials (optional fallback to local file store)
    s3_endpoint: str = os.environ.get("S3_ENDPOINT_URL", "https://6d6a5c10ad8efcf1a46b5a796eeb88c1.r2.cloudflarestorage.com")
    s3_access_key: str = os.environ.get("S3_ACCESS_KEY_ID", "YOUR_S3_ACCESS_KEY_ID")
    s3_secret_key: str = os.environ.get("S3_SECRET_ACCESS_KEY", "YOUR_S3_SECRET_ACCESS_KEY")
    s3_bucket: str = os.environ.get("S3_BUCKET_NAME", "job-applications")
    s3_public_url: str = os.environ.get("S3_PUBLIC_BASE_URL", "https://artifacts.shubhambawner.com")

config = ResumeTailorConfig()
config.output_dir.mkdir(parents=True, exist_ok=True)
