# Autonomous Job Application Ecosystem — Operations Guide

## System Architecture

7 independent pull-based services + 1 shared browser that all coordinate through Supabase.

| Service key | Name | Port | Description |
|---|---|---|---|
| `dashboard` | Jobs Dashboard | **8000** | FastAPI web UI + REST API. Open `http://127.0.0.1:8000` |
| `search` | Job Search Scheduler | — | Polls LinkedIn for new jobs every 120 s |
| `filter` | Job Filter Agent | — | AI suitability / YOE / tier evaluation (15 s poll) |
| `enrichment` | Job Enrichment System | — | Recruiter scout & email verification (20 s poll) |
| `tailor` | Resume Tailor Agent | — | ATS Google-Docs resume customizer (15 s poll) |
| `coldmailer` | Cold Mailer Agent | — | Gmail outreach draft generator (20 s poll) |
| `application` | Job Application Worker | **9222** | CDP Playwright browser worker (5 s poll) |

Dedicated persistent browser sessions across the ecosystem:
| Browser | CDP Port | Profile Directory | Used by | Launcher |
|---|---|---|---|---|
| **Application browser** | **9222** | `.browser_profile_app` | `application` worker (CDP form filler) | `.\launch_app_browser.bat` |
| **Search & Scrape browser** | **9223** | `.browser_profile_search` | `search` scheduler & JD scraper (LinkedIn session) | `.\launch_search_browser.bat` |
| **Recruiter Scout browser** | **9224** | `.browser_profile_scout` | `enrichment` recruiter scout (Google search) | `.\launch_scout_browser.bat` |

```powershell
# Start Application browser (keeps user session for portals):
.\launch_app_browser.bat

# Start Search/Scrape browser (keep open, logged into LinkedIn):
.\launch_search_browser.bat

# Start Scout browser (Google search recruiter scout):
.\launch_scout_browser.bat
```

---

## Starting the System

### Full system (all 7 services)
```powershell
.\start_all.ps1
```
or
```powershell
python start_all.py
```

### Specific services only
```powershell
.\start_all.ps1 -Apps dashboard,search,filter
# or
python start_all.py --apps dashboard,search,filter
```

### With explicit mode
```powershell
.\start_all.ps1 -Mode dev      # safe review — no real submission
.\start_all.ps1 -Mode prod     # live submission mode
```

### List all available services
```powershell
.\start_all.ps1 -List
```

### Dashboard only (most common for manual control)
```powershell
python -m jobs_dashboard
```
Then open `http://127.0.0.1:8000` in a browser.

---

## Stopping the System

- In the terminal running `start_all.ps1` / `start_all.py`: press **Ctrl+C** — all child processes are terminated gracefully.
- To kill individual services, find the PID from Task Manager or:
  ```powershell
  Get-Process python | Where-Object { $_.CommandLine -like '*jobs_dashboard*' } | Stop-Process
  ```

---

## Restarting After Code Changes

> The dashboard serves static files and Python modules — **restart is required** after any `.py` or `.html` changes.

1. Press **Ctrl+C** in the running terminal.
2. Re-run `start_all.ps1` (or the specific service module).
3. Hard-refresh the browser (`Ctrl+Shift+R`) to bypass JS/CSS cache.

---

## Individual Service Commands

```powershell
# Dashboard only
python -m jobs_dashboard

# Search scheduler
python -m job_search_system --check-interval 120

# Filter agent
python -m job_filter_agent --poll-interval 15

# Enrichment system
python -m job_enrichment_system --poll-interval 20

# Resume tailor
python -m job_resume_tailor_agent --poll-interval 15

# Cold mailer
python -m job_cold_mailer_agent --poll-interval 20

# Application worker (requires Chrome on port 9222)
python -m job_application_agent --port 9222 --poll-interval 5
```

---

## Testing Easy Apply in Isolation

```powershell
# Run one LinkedIn job application in TEST MODE (does NOT submit)
python -m job_application_agent.src.agent_runner `
    --job-url "https://www.linkedin.com/jobs/view/<JOB_ID>/" `
    --test-mode
```

**Account used:** `user@example.com` (LinkedIn) — see `job_application_agent/credentials/portal_accounts.json`.

---

## Skip Rules (application agent)

See `shared/application_skip_rules.py`.

- **LinkedIn Easy Apply** jobs are automatically skipped — user applies manually on LinkedIn.
- **Google / Microsoft / Amazon / Meta / Apple** (and their subsidiaries) are skipped.
- Skipped jobs raise a deterministic `SKIPPED_*` error stored in the task record so the dashboard right-panel shows them and allows re-triggering.

To add more companies to the skip-list, edit `SKIP_COMPANIES` in `shared/application_skip_rules.py`.

---

## Environment Variables

All secrets live in `.env` at the repo root. Do not commit this file.

| Variable | Purpose |
|---|---|
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_KEY` | Supabase publishable key |
| `REDIS_URL` | Upstash Redis connection string |
| `CLFR_*` | Cloudflare R2 storage keys |
| `SYSTEM_MODE` | `dev` (default) or `prod` |
| `RESUME_CUSTOMIZER_DEPLOYMENT_ID` | Google Apps Script deployment ID |

---

## Useful One-Liners

```powershell
# Check what's running on port 8000
Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue

# Kill anything on port 8000
$p = Get-NetTCPConnection -LocalPort 8000 | Select-Object -ExpandProperty OwningProcess; Stop-Process -Id $p -Force

# Check CDP browser availability
curl http://127.0.0.1:9222/json/version
curl http://127.0.0.1:9223/json/version
curl http://127.0.0.1:9224/json/version
```
