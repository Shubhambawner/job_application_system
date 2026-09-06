# Autonomous Job Application System

An autonomous job application engine powered by **Google Antigravity (`agy`)** and **Claude Code CLI (`claude`)**, **Playwright with Chrome DevTools Protocol (CDP)**, **Supabase**, and an **Open-Text Memory Layer**.

---

## Key Features

1. **Dual Execution Engine**:
   - Supports both Google Antigravity (`agy`) and Claude Code CLI (`claude`) as first-class orchestrators.
2. **100% Supabase-Native Architecture**:
   - Zero local SQLite or JSON profile files.
   - Master profile (`master_profile`) and rich candidate ground truth dossier (`master_dossier`) are stored directly in Supabase.
   - Audit trail, run logs, and application tasks are tracked centrally in real time.
3. **Autonomous Discovery & Filling**:
   - The agent inspects live rendered pages using Playwright's native ARIA snapshots and accessibility tree.
   - Accurately fills form fields, dropdowns, and file uploads without fragile pre-recorded selector scripts.
4. **Autonomous Visual Recording & Tab Safety**:
   - Automatically records high-resolution visual progress snapshots throughout test runs into `artifacts/<task_id>/`.
   - Protects browser health by ensuring at least 1 persistent tab remains open on CDP port 9222.
5. **Schema-Referencing Open-Text Memory (`memory/portals/`)**:
   - Playbooks store **keys, not values** (`profile["email"]`, `profile["first_name"]`, etc.).
   - Newly discovered form quirks, dynamic behaviors, and navigation steps are persisted into Markdown memory notes to minimize friction on future applications.
6. **CDP Stealth Architecture**:
   - Attaches directly to a live Chromium/Chrome browser over CDP on port 9222.
   - Inherits genuine browser fingerprints and bypasses Cloudflare/Datadome bot protections.
7. **Credentials & OTP Handling**:
   - Tracks created accounts, usernames, and passwords in `credentials/portal_accounts.json`.
   - Utilizes a reusable Master Password Token for portal accounts.
   - Inspects full raw email bodies via Gmail reader to autonomously handle OTPs, activation URLs, and redirects.
8. **Real-Time Web Dashboard**:
   - Modern management UI running on FastAPI at `http://localhost:8000`.
   - Direct form and JSON editor for candidate profile facts synchronized directly with Supabase.

---

## Quickstart & Usage

### 1. Launch the Browser (Port 9222)
```bash
# Visible window (recommended for development & visual review):
python launch_browser.py --role app

# Or discovery role:
python launch_browser.py --role search
```

### 2. Start the Web Dashboard
```bash
python server.py
# Open http://localhost:8000
```

### 3. Run Applications via CLI

```bash
# Apply to a single job posting using Claude:
python -m src.agent_runner --url "https://careers.teradata.com/jobs/..." --engine claude

# Apply using Antigravity (Gemini):
python -m src.agent_runner --url "https://careers.teradata.com/jobs/..." --engine agy

# CLI batch runner:
python apply.py --url "https://..."
```

---

## Project Structure

```text
D:\job_application_system\
├── apply.py                     # CLI batch application runner
├── server.py                    # FastAPI server & real-time REST API
├── launch_browser.py            # Chrome CDP launcher (Port 9222 / 9223)
├── AGENTS.md                    # Project agent instructions & CDP constraints
├── GEMINI.md                    # Antigravity agent configuration
├── static/
│   ├── dashboard.html           # Real-time web control center
│   └── resume.pdf               # Candidate resume for ATS uploads
├── memory/
│   ├── portals/                 # Open-text Markdown playbooks (Workday, Ashby, custom_*, etc.)
│   └── companies/               # Company-specific nuances
├── credentials/
│   └── portal_accounts.json     # Portal login credentials & master password token
├── artifacts/                   # Run-specific verification screenshots and visual records
└── src/
    ├── agent_runner.py          # Dual-engine orchestrator (agy + claude)
    ├── supabase_db.py           # Supabase client, task manager, and audit store
    ├── profile_loader.py        # Supabase-backed master profile normalizer
    ├── narrative_copilot.py     # Grounded first-person answer generator from master_dossier
    ├── credential_manager.py    # Credential and master password token management
    ├── email_service.py         # Full raw email retriever (zero-auth, redirect-safe)
    ├── memory_manager.py        # Open-text memory loader and updater
    ├── portal_detector.py       # ATS family and custom company portal classifier
    └── usage_tracker.py         # Token metrics and USD cost calculator
```
