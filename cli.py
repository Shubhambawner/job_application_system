import argparse
import json
from .service import JobEnrichmentService

def main():
    parser = argparse.ArgumentParser(description="Job Enrichment Agent CLI")
    parser.add_argument("--job-id", help="Single job posting ID to enrich")
    parser.add_argument("--run-once", action="store_true", help="Run a single enrichment pass and exit")
    parser.add_argument("--limit", type=int, default=10, help="Max pending jobs to enrich in one pass (default: 10)")
    parser.add_argument("--poll-interval", type=int, default=20, help="Polling interval in seconds for daemon mode (default: 20s)")
    args = parser.parse_args()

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
