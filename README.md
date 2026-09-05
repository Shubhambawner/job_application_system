# Autonomous Job Application System

An autonomous job application engine powered by **Google Antigravity (`agy`)**, **Playwright with Chrome DevTools Protocol (CDP)**, and an **Open-Text Memory Layer**.

---

## Key Features

1. **Autonomous Discovery & Filling**:
   - The agent inspects live rendered pages using Playwright's native ARIA snapshots and accessibility tree.
   - Accurately fills form fields, dropdowns, and file uploads without fragile pre-recorded selector scripts.
2. **Schema-Referencing Open-Text Memory (`memory/portals/`)**:
   - Playbooks store **keys, not values** (`profile["email"]`, `profile["first_name"]`, etc.).
   - At the end of every run, newly discovered form quirks, dynamic behaviors, and navigation steps are automatically persisted into Markdown memory notes to minimize friction on future applications.
3. **CDP Stealth Architecture**:
   - Attaches directly to a live Chromium/Chrome browser over CDP on port 9222.
   - Inherits genuine browser fingerprints and bypasses Cloudflare/Datadome bot protections.
   - Supports both **headed** (visible review window) and **headless** (`--headless=new`) execution.
4. **Credentials & OTP Handling**:
   - Tracks created accounts, usernames, and passwords in `credentials/portal_accounts.json`.
   - Utilizes a reusable Master Password Token for portal accounts.
   - Communicates with the Gmail MCP endpoint to fetch recent emails and automatically extract verification codes/OTPs.
5. **Detailed Auditing & Cost Tracking**:
   - Tracks prompt tokens, cache read tokens, thinking tokens, output tokens, run duration, and estimated cost in USD in `logs/audit_trail.json`.
   - Displays real-time statistics via `python apply.py --stats`.
6. **Safety First**:
   - Strictly halts on the final review page before clicking "Submit Application".

---

## Quickstart & Usage

### 1. Launch the Browser (Port 9222)
```bash
# Visible window (recommended for development & visual review):
python launch_browser.py

# Or headless mode:
python launch_browser.py --headless
```

### 2. Run Applications

```bash
# Apply to a single job posting:
python apply.py --url "https://jobs.ashbyhq.com/company/job-id/application"

# Process multiple links from dev_resources/test_inputs:
python apply.py --test-inputs

# Use a custom dynamic profile JSON:
python apply.py --url "https://..." --profile "path/to/custom_profile.json"
```

### 3. View Audit Trail & Token Stats
```bash
python apply.py --stats
```

---

## Project Structure

```text
D:\job_application_system\
├── apply.py                     # Main CLI application runner
├── launch_browser.py            # Chrome/Edge CDP launcher (Port 9222)
├── GEMINI.md                    # Project-level agent context and instructions
├── .gemini/
│   └── settings.json            # Project-scoped MCP server configurations
├── static/
│   ├── profile.json             # Base candidate profile facts
│   ├── profile-extended.json    # Additional screening Q&A facts
│   └── resume.pdf               # Resume file for ATS uploads
├── memory/
│   ├── portals/                 # Open-text Markdown playbooks (Workday, Ashby, etc.)
│   └── companies/               # Company-specific nuances
├── credentials/
│   └── portal_accounts.json     # Portal login credentials & master password token
├── logs/
│   └── audit_trail.json         # Audit logs, token metrics, and cost history
└── src/
    ├── agent_runner.py          # Antigravity CLI orchestrator
    ├── credential_manager.py    # Credential and master password token management
    ├── email_service.py         # Full raw email retriever (zero-auth, redirect-safe)
    ├── memory_manager.py        # Open-text memory loader and updater
    ├── otp_service.py           # Backward-compatible email & OTP helper
    ├── portal_detector.py       # ATS family URL classifier
    ├── profile_loader.py        # Candidate profile normalizer
    └── usage_tracker.py         # Token metrics and USD cost calculator
```
