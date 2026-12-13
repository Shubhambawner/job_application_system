"""
Live Supabase Status & Verification CLI.
Reports row counts and connection health for remote Postgres tables.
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

    print("Checking live Supabase entities...")
    stats = repo.sync_all_to_supabase()
    print(f"Supabase status: {stats['companies']} companies, {stats['contacts']} contacts, {stats['jobs']} jobs.")


if __name__ == "__main__":
    main()
