# MCP Tool & Email Reader: `Gmail-MCP-Reader` (v2 - Simplified & Zero-Auth)

## 1. Overview

This endpoint exposes a dual-interface service deployed on Google Apps Script:
1. **Direct HTTP GET Interface**: Fast, lightweight email retrieval (`/exec?seconds=180`) returning a raw JSON list of emails.
2. **Model Context Protocol (MCP) Interface**: Full JSON-RPC 2.0 interface supporting `initialize`, `tools/list`, and `tools/call` for the `get_recent_emails` tool.

---

## 2. Server Configuration Metadata

| Property | Configuration Value |
| :--- | :--- |
| **Endpoint URL** | `https://script.google.com/macros/s/YOUR_GMAIL_READ_DEPLOYMENT_ID_V2/exec` (v2) |
| **Transport Type** | HTTP / Direct GET or JSON-RPC 2.0 (`POST`) |
| **Protocol Version**| `2024-11-05` |
| **Authentication**  | **None / Open** (no Bearer token or headers required) |
| **Redirects**       | Always follows HTTP 302 to `script.googleusercontent.com/macros/echo?...` |

---

## 3. How Google Apps Script Redirects Work

When any client queries a Google Apps Script Web App (`/exec`):
1. Google executes the script and writes the output into a temporary cloud echo cache.
2. Google returns an HTTP `302 Found` with a `Location: https://script.googleusercontent.com/macros/echo?user_content_key=...` header.
3. The client follows this redirect with `GET` to retrieve the cached JSON response.

### Client-Side Handling:
- **Python `urllib` / `requests`**:
  `urllib.request.urlopen(get_url)` automatically follows 302 redirects seamlessly for `GET` requests without dropping parameters or throwing 411 errors.
- **cURL**:
  Always use the `-L` (location follow) flag:
  ```bash
  curl.exe -s -L "https://script.google.com/macros/s/YOUR_GMAIL_READ_DEPLOYMENT_ID_V1/exec?seconds=180"
  ```
- **Unified Local MCP Server (`.gemini/settings.json` & `mcp_config.json`)**:
  No hardcoded URLs in settings files! The MCP server runs directly from the consolidated Python module:
  ```json
  "gmail-reader": {
    "command": "python",
    "args": ["-m", "shared.email_service", "--mcp"]
  }
  ```
  Whenever the Apps Script URL changes, you ONLY update `DEFAULT_ENDPOINT` in `shared/email_service.py`.

---

## 4. Source Code for Apps Script (`Code.gs`)

The complete, zero-auth, redirect-safe Google Apps Script implementation is saved at:
[`dev_resources/AppsScript_Code.gs`](file:///D:/job_application_system/dev_resources/AppsScript_Code.gs).

### Deployment Steps:
1. Open [script.google.com](https://script.google.com) and open the project.
2. Replace all script content with `dev_resources/AppsScript_Code.gs`.
3. Click **Deploy** -> **Manage deployments** -> Click the pencil edit icon next to the active deployment.
4. Select **Version: New version**.
5. Ensure:
   - **Execute as**: `Me`
   - **Who has access**: `Anyone`
6. Click **Deploy**.