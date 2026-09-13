import sys
from pathlib import Path

workspace_root = Path(__file__).resolve().parents[3]
if str(workspace_root) not in sys.path:
    sys.path.insert(0, str(workspace_root))

from shared.email_service import EmailService

def main():
    svc = EmailService()
    print("Fetching recent emails from Apps Script...")
    emails = svc.fetch_recent_emails(seconds=1800)
    print(f"Total emails fetched: {len(emails)}")
    for i, em in enumerate(emails[:10]):
        print(f"[{i+1}] {em.get('date')} | From: {em.get('from')} | Subject: {em.get('subject')}")

if __name__ == "__main__":
    main()
