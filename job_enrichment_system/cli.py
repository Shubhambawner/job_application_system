import argparse
import json
from .service import JobEnrichmentService

def main():
    parser = argparse.ArgumentParser(description="Job Enrichment Agent CLI")
    parser.add_argument("--job-id", help="Single job posting ID to enrich")
    parser.add_argument("--linkedin-url", "--url", dest="linkedin_url", help="Direct LinkedIn profile URL to resolve email for")
    parser.add_argument("--name", help="Full name of target contact (optional)")
    parser.add_argument("--company", help="Target company name (optional)")
    parser.add_argument("--domain", help="Target company domain (optional)")
    parser.add_argument("--run-once", action="store_true", help="Run a single enrichment pass and exit")
    parser.add_argument("--limit", type=int, default=10, help="Max pending jobs to enrich in one pass (default: 10)")
    parser.add_argument("--poll-interval", type=int, default=20, help="Polling interval in seconds for daemon mode (default: 20s)")
    args = parser.parse_args()

    if args.linkedin_url or (args.name and (args.company or args.domain)):
        from .email_finder import EmailFinder
        finder = EmailFinder()
        result = finder.find_email(
            linkedin_url=args.linkedin_url,
            full_name=args.name,
            company=args.company,
            domain=args.domain
        )
        print("\n" + "=" * 50)
        print("EMAIL FINDER RESULT:")
        print("=" * 50)
        print(json.dumps(result, indent=2))
        return

    service = JobEnrichmentService()

    if args.job_id:
        result = service.enrich_job(args.job_id)
        print(json.dumps(result, indent=2))
    elif args.run_once:
        result = service.process_pending_enrichments(limit=args.limit)
        print(json.dumps(result, indent=2))
    else:
        # Default mode: continuous pull-based daemon
        service.start_daemon(poll_interval_seconds=args.poll_interval)

if __name__ == "__main__":
    main()
