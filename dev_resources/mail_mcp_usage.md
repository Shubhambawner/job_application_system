# Autonomous Email & Verification Service Documentation

## 1. System Architecture

The email retrieval system consists of two cleanly separated layers:

1. **Cloud Backend (Google Apps Script Web App)**:
   - Runs in the user's Google account with access to the Gmail inbox (`GmailApp.getInboxThreads`).
   - Serves as a lightweight, zero-auth HTTP Web App endpoint (`/exec?seconds=180`).
   - Follows Google's HTTP `302 Found` redirect flow to retrieve the JSON list of recent emails.

2. **Local Unified Service ([`shared/email_service.py`](file:///D:/job_application_system/shared/email_service.py))**:
   - **Single Source of Truth**: All URL construction, deployment ID mapping, redirect handling, and parsing live here.
   - **Local stdio MCP Server**: Directly exposes `get_recent_emails`, `get_latest_otp`, and `get_activation_link` to Antigravity (`agy`) and Claude Code (`claude`) over standard IO (`--mcp`).
   - **Zero Hardcoded URLs in Settings**: `.gemini/settings.json` and `mcp_config.json` simply call `python -m shared.email_service --mcp`.

```mermaid
flowchart LR
    A[Autonomous Agent<br/>agy / claude] -->|stdio MCP / CLI| B[shared.email_service<br/>Local Python Service]
    B -->|HTTP GET / 302 Redirect| C[Google Apps Script<br/>/exec?seconds=N]
    C -->|GmailApp API| D[(User Gmail Inbox)]
```

---

## 2. Parameterised Deployment IDs

Apps Script URLs follow the pattern:
```
https://script.google.com/macros/s/<DEPLOYMENT_ID>/exec
```

Instead of modifying configuration files across the codebase, you can interchange deployments easily:

### A. In [`shared/email_service.py`](file:///D:/job_application_system/shared/email_service.py):
Edit the active `DEFAULT_DEPLOYMENT_ID` or register a new alias in `DEPLOYMENT_REGISTRY`:
```python
DEPLOYMENT_REGISTRY = {
    "v1": "YOUR_GMAIL_READ_DEPLOYMENT_ID_V1",
    "v2": "YOUR_GMAIL_READ_DEPLOYMENT_ID_V2",
    "v3": "YOUR_GMAIL_READ_DEPLOYMENT_ID",
}
```

### B. Via Environment Variable:
```bash
export GMAIL_DEPLOYMENT_ID="YOUR_GMAIL_READ_DEPLOYMENT_ID_V2"
```

### C. Via CLI Flag (`--id`):
```bash
# Query using version alias
python -m shared.email_service --id v2 --seconds 300

# Query using raw deployment ID
python -m shared.email_service --id AKfycb_custom_deployment_id --seconds 300

# Extract OTP directly from a specific deployment
python -m shared.email_service --id v2 --otp
```

### D. In Python Code:
```python
from shared.email_service import EmailService, email_service

# Use default active deployment
emails = email_service.fetch_recent_emails(seconds=300)

# Or instantiate with a specific deployment
v1_service = EmailService(deployment_id_or_url="v1")
```

---

## 3. How Agents Consume Email & OTP Data

### Method 1: Local MCP Tool (Preferred for Autonomous Agents)
Antigravity and Claude CLI invoke `gmail-reader` via stdio:
- **`get_recent_emails(seconds=300)`**: Returns raw emails with `subject`, `from`, `date`, `plainBody`, and `htmlBody`.
- **`get_latest_otp(keywords=['workday'], seconds=180)`**: Automatically parses and extracts 4/6/8-digit numeric verification codes.
- **`get_activation_link(seconds=180)`**: Automatically parses and extracts account activation and confirmation URLs.

### Method 2: CLI Subprocess
Agents or automation scripts can invoke the CLI directly:
```bash
# Get raw email JSON
python -m shared.email_service --seconds 300

# Get latest OTP code directly
python -m shared.email_service --otp

# Get latest activation link directly
python -m shared.email_service --link
```

---

## 4. Google Apps Script Deployment Reference

The script running in Google Apps Script is stored locally in [`dev_resources/AppsScript_Code.gs`](file:///D:/job_application_system/job_application_agent/dev_resources/AppsScript_Code.gs).

### Crucial Deployment Settings (To Prevent HTTP 403 Forbidden):
1. Open [script.google.com](https://script.google.com) and open your project.
2. Click **Deploy** -> **Manage deployments** -> Click the **Edit (pencil)** icon.
3. Select **Version: New version**.
4. Configure:
   - **Execute as**: `Me (<your-email>)`
   - **Who has access**: `Anyone` *(Mandatory: if set to "Only myself", external HTTP calls fail with 403)*
5. Click **Deploy** and copy the resulting **Deployment ID**.
6. Paste the new Deployment ID into `shared/email_service.py` under `DEFAULT_DEPLOYMENT_ID` or pass it via `GMAIL_DEPLOYMENT_ID`.
