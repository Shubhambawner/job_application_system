import argparse
import json
from .service import ColdMailerService

def main():
    parser = argparse.ArgumentParser(description="Job Cold Mailer Agent CLI")
    parser.add_argument("--job-id", help="Single job posting ID to generate cold email draft for")
    parser.add_argument("--limit", type=int, default=10, help="Max pending jobs to process for cold email drafting")
    args = parser.parse_args()

    service = ColdMailerService()

    if args.job_id:
        result = service.draft_for_job(args.job_id)
        print(json.dumps(result, indent=2))
    else:
        result = service.process_pending_outreach(limit=args.limit)
        print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
