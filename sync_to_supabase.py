"""
Manual / Scheduled Sync CLI from local data_storage to Supabase.
Safely upserts all cached companies, contacts, and job postings to remote Postgres tables.
"""

import logging
from .repository import JobRepository

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("SupabaseSync")


def main():
    repo = JobRepository()
    if not repo.supabase:
        print("Error: Supabase client is not configured or SUPABASE_URL / SUPABASE_KEY missing.")
        return

    print("Initiating full sync of local data_storage to Supabase...")
    stats = repo.sync_all_to_supabase()
    print(f"Sync finished: {stats['companies']} companies, {stats['contacts']} contacts, {stats['jobs']} jobs.")


if __name__ == "__main__":
    main()
