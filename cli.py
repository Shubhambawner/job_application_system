import argparse
import json
from .service import ResumeTailorService
from .tailor_engine import ResumeTailorEngine

def main():
    parser = argparse.ArgumentParser(description="Job Resume Tailor Agent CLI")
    parser.add_argument("--job-id", help="Single job posting ID to tailor resume for")
    parser.add_argument("--limit", type=int, default=5, help="Max pending jobs to tailor in batch")
    parser.add_argument("--title", help="Manual job title for standalone tailoring")
    parser.add_argument("--company", help="Manual company name for standalone tailoring")
    parser.add_argument("--jd-file", help="Path to text file containing job description")
    args = parser.parse_args()

    service = ResumeTailorService()

    if args.job_id:
        result = service.tailor_for_job(args.job_id)
        print(json.dumps(result, indent=2))
    elif args.title and args.company and args.jd_file:
        from pathlib import Path
        jd_text = Path(args.jd_file).read_text(encoding="utf-8")
        engine = ResumeTailorEngine()
        result = engine.tailor_resume(args.title, args.company, jd_text)
        print(json.dumps(result, indent=2))
    else:
        result = service.process_pending_jobs(limit=args.limit)
        print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
