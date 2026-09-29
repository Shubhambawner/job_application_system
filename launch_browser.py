import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Dict, Any, Optional

try:
    from job_application_agent.src.config import config
except ModuleNotFoundError:
    from src.config import config

BASE_DIR = config.base_dir

DEFAULT_CHROME_PATHS = [
    Path(os.environ.get("PROGRAMFILES", "C:\\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")) / "Google" / "Chrome" / "Application" / "chrome.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
]

BROWSER_ROLES: Dict[str, Dict[str, Any]] = {
    "app": {
        "port": config.app_cdp_port,
        "profile_dir": str(config.app_browser_profile),
        "description": "Job Application Agent (Headful / Visible)",
        "default_headless": False
    },
    "search": {
        "port": config.search_cdp_port,
        "profile_dir": str(config.search_browser_profile),
        "description": "Web Search & Scraping Agent (Headless or Headful)",
        "default_headless": True
    },
    "scout": {
        "port": config.scout_cdp_port,
        "profile_dir": str(config.scout_browser_profile),
        "description": "Recruiter Scout Agent (Google / Web Search)",
        "default_headless": True
    }
}


def find_browser_executable() -> Path:
    for path in DEFAULT_CHROME_PATHS:
        if path.exists():
            return path
    raise FileNotFoundError("Could not find Google Chrome or Microsoft Edge executable on standard Windows paths.")


def is_port_open(port: int = 9222) -> bool:
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/json/version", timeout=1) as resp:
            return resp.status == 200
    except Exception:
        return False


def get_browser_status() -> Dict[str, Any]:
    """Returns the live status of all configured browser instances."""
    status = {}
    for role, cfg in BROWSER_ROLES.items():
        open_state = is_port_open(cfg["port"])
        status[role] = {
            "port": cfg["port"],
            "open": open_state,
            "description": cfg["description"],
            "profile_dir": cfg["profile_dir"]
        }
    return status


def _launch_windows_detached(cmd_args: list) -> bool:
    """Spawns process via Win32_Process.Create so it runs completely independent of calling Python process and Job Objects."""
    try:
        cmd_str = subprocess.list2cmdline(cmd_args)
        ps_cmd = f"Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{{CommandLine = '{cmd_str}'}}"
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=10
        )
        return res.returncode == 0
    except Exception:
        return False


def launch_browser(
    role: str = "app",
    headless: Optional[bool] = None,
    port: Optional[int] = None,
    user_data_dir: Optional[str] = None
) -> Optional[subprocess.Popen]:
    """Launches an isolated Chrome instance for the specified agent role."""
    cfg = BROWSER_ROLES.get(role, BROWSER_ROLES["app"])
    port = port or cfg["port"]
    
    if headless is None:
        headless = cfg.get("default_headless", False)

    if is_port_open(port):
        print(f"[browser:{role}] Browser already running with CDP on port {port}.")
        return None

    exe = find_browser_executable()
    if user_data_dir is None:
        target_dir = BASE_DIR / cfg["profile_dir"]
        # If migrating from old single .browser_profile
        old_dir = BASE_DIR / ".browser_profile"
        if not target_dir.exists() and old_dir.exists() and role == "app":
            try:
                shutil.copytree(str(old_dir), str(target_dir))
            except Exception:
                pass
        target_dir.mkdir(parents=True, exist_ok=True)
        user_data_dir = str(target_dir.resolve())

    args = [
        str(exe),
        f"--remote-debugging-port={port}",
        f"--user-data-dir={user_data_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-blink-features=AutomationControlled",
    ]
    if headless:
        args.append("--headless=new")

    mode_str = "headless" if headless else "visible"
    print(f"[browser:{role}] Launching {mode_str} instance on port {port} (Profile: {user_data_dir})")
    proc = None
    if sys.platform == "win32":
        # Launch via WMI so Chrome is completely independent of the calling process/Job Object
        launched_wmi = _launch_windows_detached(args)
        if not launched_wmi:
            creationflags = (
                subprocess.CREATE_NEW_PROCESS_GROUP
                | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            )
            try:
                proc = subprocess.Popen(
                    args,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creationflags
                )
            except Exception:
                pass
    else:
        proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Wait for CDP endpoint to respond
    for _ in range(25):
        time.sleep(0.4)
        if is_port_open(port):
            print(f"[browser:{role}] Successfully connected to CDP on port {port}.")
            return proc

    print(f"[browser:{role}] Warning: Instance launched but CDP port {port} did not respond within 10s.")
    return proc


def launch_all(app_headless: bool = False, search_headless: bool = True):
    """Launches both application and search browser instances concurrently."""
    print("[browsers] Launching all dedicated agent browser instances...")
    p1 = launch_browser(role="app", headless=app_headless)
    p2 = launch_browser(role="search", headless=search_headless)
    return p1, p2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-Instance Chrome CDP Launcher for Autonomous Agents.")
    parser.add_argument("--role", choices=["app", "search", "scout"], default="app", help="Agent role (app: 9222, search: 9223, scout: 9224)")
    parser.add_argument("--all", action="store_true", help="Launch both instances simultaneously")
    parser.add_argument("--headless", action="store_true", help="Force headless mode")
    parser.add_argument("--headful", action="store_true", help="Force visible headful mode")
    parser.add_argument("--port", type=int, default=None, help="Custom CDP port override")
    args = parser.parse_args()

    if args.all:
        p1, p2 = launch_all(
            app_headless=(not args.headful if args.headful else False),
            search_headless=(False if args.headful else True)
        )
        print("[browsers] Both instances running. Press Ctrl+C to terminate.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            if p1:
                p1.terminate()
            if p2:
                p2.terminate()
            print("[browsers] All browser instances terminated.")
    else:
        is_headless = None
        if args.headless:
            is_headless = True
        elif args.headful:
            is_headless = False

        proc = launch_browser(role=args.role, headless=is_headless, port=args.port)
        if proc:
            print(f"[browser:{args.role}] Process PID: {proc.pid}. Press Ctrl+C to terminate.")
            try:
                proc.wait()
            except KeyboardInterrupt:
                proc.terminate()
                print(f"[browser:{args.role}] Terminated.")
