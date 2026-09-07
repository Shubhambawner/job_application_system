import sys
from pathlib import Path

agent_src = Path("D:/job_application_system/job_application_agent")
sys.path.insert(0, str(agent_src))

from src.email_service import EmailService

def main():
    svc = EmailService()
    print("Fetching recent emails from Apps Script...")
    emails = svc.fetch_recent_emails(seconds=1800)
    print(f"Total emails fetched: {len(emails)}")
    for i, em in enumerate(emails[:10]):
        print(f"[{i+1}] {em.get('date')} | From: {em.get('from')} | Subject: {em.get('subject')}")

if __name__ == "__main__":
    main()
