import argparse
import json
from .service import JobEnrichmentService

def main():
    parser = argparse.ArgumentParser(description="Job Enrichment Agent CLI")
    parser.add_argument("--job-id", help="Single job posting ID to enrich")
    parser.add_argument("--limit", type=int, default=10, help="Max pending jobs to enrich in batch")
    args = parser.parse_args()

    service = JobEnrichmentService()

    if args.job_id:
        result = service.enrich_job(args.job_id)
        print(json.dumps(result, indent=2))
    else:
        result = service.process_pending_enrichments(limit=args.limit)
        print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
