"""
Master System Starter & Process Supervisor.
Launches and monitors all independent pull-based services and apps across the ecosystem:
  1. jobs_dashboard           - Central web command dashboard & REST API (Port 8000)
  2. job_search_system        - Autonomous polling scheduler & scraper daemon
  3. job_filter_agent         - Autonomous YOE/tier/comp filter daemon
  4. job_enrichment_system    - Recruiter & email cascading discovery daemon
  5. job_resume_tailor_agent  - ATS resume specialization & de-templating daemon
  6. job_cold_mailer_agent    - Gmail cold outreach draft generation daemon
  7. job_application_agent    - Capacity-aware autonomous browser application worker (Port 9222)
"""

import argparse
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

WORKSPACE_ROOT = Path(__file__).resolve().parent
PYTHON_EXE = sys.executable

# Ecosystem Apps Registry
REGISTERED_APPS = {
    "dashboard": {
        "name": "Jobs Dashboard",
        "description": "FastAPI Web Dashboard & Metrics API (http://127.0.0.1:8000)",
        "command": [PYTHON_EXE, "-m", "jobs_dashboard"],
        "cwd": str(WORKSPACE_ROOT),
        "color": "\033[96m",  # Cyan
    },
    "search": {
        "name": "Job Search Scheduler",
        "description": "Continuous scraping scheduler daemon (search_configs.json)",
        "command": [PYTHON_EXE, "-m", "job_search_system", "--check-interval", "120"],
        "cwd": str(WORKSPACE_ROOT),
        "color": "\033[94m",  # Blue
    },
    "filter": {
        "name": "Job Filter Agent",
        "description": "Pull-based YOE, Tier 1, & Comp evaluation daemon",
        "command": [PYTHON_EXE, "-m", "job_filter_agent", "--poll-interval", "15"],
        "cwd": str(WORKSPACE_ROOT),
        "color": "\033[92m",  # Green
    },
    "enrichment": {
        "name": "Job Enrichment System",
        "description": "Recruiter scout & cascading email verification daemon",
        "command": [PYTHON_EXE, "-m", "job_enrichment_system", "--poll-interval", "20"],
        "cwd": str(WORKSPACE_ROOT),
        "color": "\033[95m",  # Magenta
    },
    "tailor": {
        "name": "Resume Tailor Agent",
        "description": "ATS resume archetype/sub-type matcher & PDF generator daemon",
        "command": [PYTHON_EXE, "-m", "job_resume_tailor_agent", "--poll-interval", "15"],
        "cwd": str(WORKSPACE_ROOT),
        "color": "\033[93m",  # Yellow
    },
    "coldmailer": {
        "name": "Cold Mailer Agent",
        "description": "Template parameter hydration & Gmail draft generator daemon",
        "command": [PYTHON_EXE, "-m", "job_cold_mailer_agent", "--poll-interval", "20"],
        "cwd": str(WORKSPACE_ROOT),
        "color": "\033[91m",  # Red
    },
    "application": {
        "name": "Job Application Worker",
        "description": "Capacity-aware autonomous CDP browser worker (Port 9222)",
        "command": [PYTHON_EXE, "-m", "job_application_agent", "--port", "9222", "--poll-interval", "5"],
        "cwd": str(WORKSPACE_ROOT),
        "color": "\033[97m",  # White
    },
}

RESET_COLOR = "\033[0m"


class SystemSupervisor:
    """Manages spawning, streaming logs, and clean termination of all agent apps."""

    def __init__(self, selected_app_keys: List[str]):
        self.selected_keys = selected_app_keys
        self.processes: Dict[str, subprocess.Popen] = {}
        self.threads: List[threading.Thread] = []
        self.running = False

    def _stream_output(self, key: str, proc: subprocess.Popen):
        """Reads stdout/stderr lines from child process and prefixes them."""
        prefix_color = REGISTERED_APPS[key]["color"]
        tag = f"[{REGISTERED_APPS[key]['name']}]"
        
        try:
            for line in iter(proc.stdout.readline, ""):
                if not line and proc.poll() is not None:
                    break
                line_str = line.strip()
                if line_str:
                    print(f"{prefix_color}{tag:<24}{RESET_COLOR} {line_str}", flush=True)
        except Exception:
            pass

    def start_all(self):
        """Spawns all selected processes."""
        self.running = True
        print("=" * 80)
        print("🚀 STARTING AUTONOMOUS JOB APPLICATION ECOSYSTEM")
        print(f"   Active Services: {', '.join(self.selected_keys)}")
        print("   Press Ctrl+C to terminate all services gracefully.")
        print("=" * 80 + "\n", flush=True)

        for key in self.selected_keys:
            app_meta = REGISTERED_APPS[key]
            print(f"[*] Launching {app_meta['name']} -> {' '.join(app_meta['command'])}")
            try:
                proc = subprocess.Popen(
                    app_meta["command"],
                    cwd=app_meta["cwd"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    env={**os.environ, "PYTHONUNBUFFERED": "1"}
                )
                self.processes[key] = proc
                t = threading.Thread(target=self._stream_output, args=(key, proc), daemon=True)
                t.start()
                self.threads.append(t)
            except Exception as e:
                print(f"[!] Failed to launch {app_meta['name']}: {e}")

        # Supervise loop
        try:
            while self.running:
                for key, proc in list(self.processes.items()):
                    ret = proc.poll()
                    if ret is not None:
                        print(f"\n[!] Service '{REGISTERED_APPS[key]['name']}' exited with code {ret}")
                time.sleep(1.0)
        except KeyboardInterrupt:
            print("\n[!] KeyboardInterrupt received. Initiating graceful shutdown...")
            self.stop_all()

    def stop_all(self):
        """Cleanly terminates all child processes."""
        self.running = False
        print("\n[*] Stopping all active services...")
        for key, proc in self.processes.items():
            if proc.poll() is None:
                try:
                    proc.terminate()
                    # Wait briefly for graceful termination
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    print(f"    - Stopped {REGISTERED_APPS[key]['name']}")
                except Exception as e:
                    print(f"    - Error stopping {REGISTERED_APPS[key]['name']}: {e}")
        print("[✓] All services stopped cleanly.\n")


def main():
    parser = argparse.ArgumentParser(
        description="Master System Starter: Launches and supervises all autonomous agent services."
    )
    parser.add_argument(
        "--apps",
        type=str,
        default="all",
        help=f"Comma-separated list of apps to run: {','.join(REGISTERED_APPS.keys())} or 'all' (default: all)"
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all registered agent applications and exit"
    )
    parser.add_argument(
        "--mode",
        type=str,
        choices=["dev", "prod"],
        default=None,
        help="Set global system mode at launch ('dev' for safe review, 'prod' for live submission)"
    )

    args = parser.parse_args()

    if args.list:
        print("\n=================================================================")
        print("         AUTONOMOUS JOB APPLICATION SYSTEM - SERVICES")
        print("=================================================================")
        for key, info in REGISTERED_APPS.items():
            print(f"  • {key:<12} : {info['name']}")
            print(f"    Description: {info['description']}")
            print(f"    Command    : {' '.join(info['command'])}\n")
        print("=================================================================\n")
        return

    # Optionally set system mode
    if args.mode:
        from shared.system_mode import set_global_system_mode
        set_global_system_mode(args.mode)
        print(f"[✓] Initialized global system mode to: {args.mode.upper()}")

    # Determine which apps to start
    if args.apps.lower() == "all":
        selected_keys = list(REGISTERED_APPS.keys())
    else:
        selected_keys = [k.strip().lower() for k in args.apps.split(",") if k.strip().lower() in REGISTERED_APPS]
        if not selected_keys:
            print(f"[!] No valid apps specified in '{args.apps}'. Available: {list(REGISTERED_APPS.keys())}")
            sys.exit(1)

    supervisor = SystemSupervisor(selected_keys)
    supervisor.start_all()


if __name__ == "__main__":
    main()
