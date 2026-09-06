import argparse
import re
import sys
from pathlib import Path
from typing import List

from src.config import config
from launch_browser import is_port_open, launch_browser
from src.agent_runner import AgentRunner
from src.profile_loader import load_candidate_profile
from src.usage_tracker import UsageTracker

TEST_INPUTS_PATH = config.test_inputs_path


def parse_test_inputs(filepath: Optional[Path] = None) -> List[str]:
    """Parse valid URLs from test_inputs file."""
    path = filepath or config.test_inputs_path
    if not path.exists():
        print(f"[error] Test inputs file not found at {path}")
        return []

    lines = path.read_text(encoding="utf-8").splitlines()
    urls = []
    for line in lines:
        line = line.strip()
        if line.startswith("http://") or line.startswith("https://"):
            urls.append(line)
    return urls


def main():
    parser = argparse.ArgumentParser(description="Autonomous Job Application Runner")
    parser.add_argument("--url", type=str, help="Job application URL to process")
    parser.add_argument("--engine", type=str, default=config.default_engine, choices=["claude", "agy"], help="Execution engine (claude or agy)")
    parser.add_argument("--test-inputs", action="store_true", help="Process job URLs from test_inputs")
    parser.add_argument("--headless", action="store_true", help="Run browser in headless mode")
    parser.add_argument("--profile", type=str, help="Custom path to candidate profile JSON")
    parser.add_argument("--real", action="store_true", help="Execute REAL submission (default is safe TEST mode that stops at review)")
    parser.add_argument("--stats", action="store_true", help="Display overall token and cost usage statistics")

    args = parser.parse_args()




    tracker = UsageTracker()

    if args.stats:
        stats = tracker.get_summary_stats()
        print("\n" + "=" * 50)
        print("         JOB APPLICATION SYSTEM USAGE STATS")
        print("=" * 50)
        print(f"Total Applications Attempted: {stats['total_applications']}")
        print(f"Successful / Ready Runs:     {stats['successful_runs']}")
        print(f"Total Tokens Consumed:       {stats['total_tokens_consumed']:,}")
        print(f"Total Estimated Cost:        ${stats['total_cost_usd']:.4f} USD")
        print("=" * 50 + "\n")
        return

    # Determine targets
    urls_to_process = []
    if args.url:
        urls_to_process.append(args.url)
    elif args.test_inputs:
        urls_to_process = parse_test_inputs()
        print(f"[setup] Loaded {len(urls_to_process)} job target(s) from dev_resources/test_inputs")
    else:
        parser.print_help()
        sys.exit(1)

    # Ensure browser with CDP on port 9222 is running
    if not is_port_open(9222):
        print(f"[browser] Starting browser on port 9222 (headless={args.headless})...")
        launch_browser(headless=args.headless, port=9222)

    runner = AgentRunner()

    # Load profile override if provided
    profile_data = None
    if args.profile:
        profile_path = Path(args.profile)
        if profile_path.exists():
            profile_data = load_candidate_profile(base_profile_path=profile_path)
        else:
            print(f"[warning] Specified profile {args.profile} not found, using Supabase master profile")

    for idx, url in enumerate(urls_to_process, 1):
        print(f"\n>>> [{idx}/{len(urls_to_process)}] Processing target:")
        print(f"    {url}")
        runner.run_application(job_url=url, profile_override=profile_data, test_mode=not args.real, engine=args.engine)

    print("\n[done] All requested applications processed.")


if __name__ == "__main__":
    main()
