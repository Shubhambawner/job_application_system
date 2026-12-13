import argparse
import logging
from .service import JobFilterService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("JobFilterCLI")


def main():
    parser = argparse.ArgumentParser(description="Job Filter Agent CLI")
    parser.add_argument("--job-id", type=str, default=None, help="Evaluate a specific job ID")
    parser.add_argument("--run-once", action="store_true", help="Run a single evaluation pass and exit")
    parser.add_argument("--limit", type=int, default=50, help="Maximum number of jobs to evaluate in one pass (default: 50)")
    parser.add_argument("--poll-interval", type=int, default=15, help="Polling interval in seconds for daemon mode (default: 15s)")
    args = parser.parse_args()

    service = JobFilterService()

    if args.job_id:
        jobs = service._load_jobs()
        target = None
        target_key = None
        for k, v in jobs.items():
            if v.get("source_job_id") == args.job_id or k == args.job_id:
                target = v
                target_key = k
                break
        if not target:
            print(f"Job '{args.job_id}' not found in repository.")
            return

        decision = service.filter_and_record_job(target_key, target)
        print(f"\nDecision for {args.job_id}: {decision.decision} [{decision.reason}]")
        print(f"Explanation: {decision.explanation}")
        print(f"Company Tier: {decision.company_tier}")
        if decision.estimated_tc_lpa:
            print(f"Estimated TC: {decision.estimated_tc_lpa}")
        if decision.extracted_yoe is not None:
            print(f"Extracted YOE: {decision.extracted_yoe} yrs")
    elif args.run_once:
        stats = service.process_all_pending_jobs(limit=args.limit)
        print("\n==================================================")
        print(f"Single Filter Pass: {stats['approved_yes']} YES, {stats['rejected_no']} NO (Total: {stats['total']})")
        print("==================================================")
    else:
        # Default mode: continuous pull-based daemon
        service.start_daemon(poll_interval_seconds=args.poll_interval)


if __name__ == "__main__":
    main()
