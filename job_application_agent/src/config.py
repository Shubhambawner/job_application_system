"""
Centralized configuration for the Job Application Agent.
Allows all directory paths, endpoints, ports, engines, and ecosystem integration URLs
to be configured via environment variables, with clean fallbacks.
Zero hardcoded relative paths in business logic.
"""

import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

# Try loading .env from current working directory, then from agent dir, then parent
current_dir = Path.cwd()
load_dotenv(current_dir / ".env")

_MODULE_DIR = Path(__file__).resolve().parent
_AGENT_DEFAULT_DIR = _MODULE_DIR.parent
load_dotenv(_AGENT_DEFAULT_DIR / ".env")
load_dotenv(_AGENT_DEFAULT_DIR.parent / ".env")


class AgentConfig:
    """Configurable settings for the Job Application Agent."""

    def __init__(self):
        # Base agent root directory
        self.base_dir: Path = Path(os.getenv("JOB_APP_BASE_DIR", str(_AGENT_DEFAULT_DIR))).resolve()

        # Directories
        self.static_dir: Path = Path(os.getenv("JOB_APP_STATIC_DIR", str(self.base_dir / "static"))).resolve()
        self.artifacts_dir: Path = Path(os.getenv("JOB_APP_ARTIFACTS_DIR", str(self.base_dir / "artifacts"))).resolve()
        self.logs_dir: Path = Path(os.getenv("JOB_APP_LOGS_DIR", str(self.base_dir / "logs"))).resolve()
        self.memory_dir: Path = Path(os.getenv("JOB_APP_MEMORY_DIR", str(self.base_dir / "memory"))).resolve()
        self.credentials_dir: Path = Path(os.getenv("JOB_APP_CREDENTIALS_DIR", str(self.base_dir / "credentials"))).resolve()
        self.config_dir: Path = Path(os.getenv("JOB_APP_CONFIG_DIR", str(self.base_dir / "config"))).resolve()
        self.dev_resources_dir: Path = Path(os.getenv("JOB_APP_DEV_RESOURCES_DIR", str(self.base_dir / "dev_resources"))).resolve()
        self.screenshots_dir: Path = Path(os.getenv("JOB_APP_SCREENSHOTS_DIR", str(self.base_dir / "screenshots"))).resolve()

        # Files
        self.default_resume_path: Path = Path(os.getenv("JOB_APP_RESUME_PATH", str(self.static_dir / "resume.pdf"))).resolve()
        self.credentials_file: Path = Path(os.getenv("JOB_APP_CREDENTIALS_FILE", str(self.credentials_dir / "portal_accounts.json"))).resolve()
        self.audit_file: Path = Path(os.getenv("JOB_APP_AUDIT_FILE", str(self.logs_dir / "audit_trail.json"))).resolve()
        self.models_config_path: Path = Path(os.getenv("JOB_APP_MODELS_CONFIG_PATH", str(self.config_dir / "models.json"))).resolve()
        self.test_inputs_path: Path = Path(os.getenv("JOB_APP_TEST_INPUTS_PATH", str(self.dev_resources_dir / "test_inputs"))).resolve()

        # Browser Profiles & Ports
        self.browser_profiles_dir: Path = Path(os.getenv("JOB_APP_BROWSER_PROFILES_DIR", str(self.base_dir))).resolve()
        self.app_browser_profile: Path = Path(os.getenv("JOB_APP_BROWSER_PROFILE", str(self.browser_profiles_dir / ".browser_profile_app"))).resolve()
        self.search_browser_profile: Path = Path(os.getenv("JOB_SEARCH_BROWSER_PROFILE", str(self.browser_profiles_dir / ".browser_profile_search"))).resolve()
        self.scout_browser_profile: Path = Path(os.getenv("JOB_SCOUT_BROWSER_PROFILE", str(self.browser_profiles_dir / ".browser_profile_scout"))).resolve()
        self.app_cdp_port: int = int(os.getenv("BROWSER_CDP_PORT", os.getenv("APP_CDP_PORT", "9222")))
        self.search_cdp_port: int = int(os.getenv("SEARCH_BROWSER_CDP_PORT", os.getenv("SEARCH_CDP_PORT", "9223")))
        self.scout_cdp_port: int = int(os.getenv("SCOUT_BROWSER_CDP_PORT", os.getenv("SCOUT_CDP_PORT", "9224")))

        # Server Settings
        self.server_host: str = os.getenv("JOB_APP_SERVER_HOST", "0.0.0.0")
        self.server_port: int = int(os.getenv("JOB_APP_SERVER_PORT", "8000"))

        # Engine & Model Settings
        self.default_engine: str = os.getenv("JOB_APP_DEFAULT_ENGINE", "claude")
        self.model_claude: str = os.getenv("JOB_APP_MODEL_CLAUDE", "claude-haiku-low")
        self.model_agy: str = os.getenv("JOB_APP_MODEL_AGY", "gemini-3.6-flash-low")

        # Database (Supabase)
        self.supabase_url: str = os.getenv("SUPABASE_URL", "https://pxvpyxgqfqucisffomzg.supabase.co")
        self.supabase_key: str = (
            os.getenv("SUPABASE_SERVICE_ROLE_KEY")
            or os.getenv("SUPABASE_KEY")
            or "YOUR_SUPABASE_PUBLISHABLE_KEY"
        )

        # Ecosystem Integration Settings (from agent_design.md)
        # Agent 3: Application Question Answering Agent endpoint
        self.qa_agent_url: Optional[str] = os.getenv("QA_AGENT_URL", None)
        # Agent 4: Resume Finetuning Agent endpoint
        self.resume_finetuner_url: Optional[str] = os.getenv("RESUME_FINETUNER_URL", None)
        # Agent 2: Job Analysis Agent endpoint
        self.job_analysis_url: Optional[str] = os.getenv("JOB_ANALYSIS_URL", None)

    def ensure_directories(self):
        """Ensure all runtime directories exist."""
        for directory in [
            self.static_dir,
            self.artifacts_dir,
            self.logs_dir,
            self.memory_dir,
            self.credentials_dir,
            self.config_dir,
            self.screenshots_dir,
        ]:
            directory.mkdir(parents=True, exist_ok=True)


config = AgentConfig()
