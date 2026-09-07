import sys
from pathlib import Path

# Ensure root workspace is on sys.path for shared package import
_root = Path(__file__).resolve().parent.parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from shared.otp_service import OTPService, EmailService, DEFAULT_ENDPOINT, DEFAULT_TOKEN

__all__ = ["OTPService", "EmailService", "DEFAULT_ENDPOINT", "DEFAULT_TOKEN"]
