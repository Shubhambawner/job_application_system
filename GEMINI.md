origin conversation:
agy --conversation=2c47c370-ca77-4e29-b82a-ef35d861ff11

# Project Context: Autonomous Job Application System

This repository contains an autonomous job application system powered by dual execution engines (Antigravity `agy` and Claude Code `claude`), Playwright with CDP, Supabase persistent storage, and an open-text procedural memory layer.

## Architecture & Data Storage (100% Supabase)
- **Primary Database**: All tasks, queue items, and layered artifact metadata are stored directly in Supabase (`tasks`, `task_queue`, `task_artifacts`).
- **Zero SQLite & Zero Local JSON Profile**: No SQLite databases (`jobs.db`) or local candidate JSON files exist. The candidate master profile and ground truth dossier are stored and managed directly in Supabase (`id: "master_profile"`, `id: "master_dossier"`).
- **Dual Execution Engines**:
  - `claude` (Claude Code CLI, e.g. `claude-haiku-low`)
  - `agy` (Antigravity CLI, e.g. `gemini-3.6-flash-low`, `gemini-3.7-flash-high`)
  - Both engines share identical MCP browser tools via CDP on port 9222 and the same Supabase database.
- **Autonomous Visual Recorder**:
  - Automatically captures CDP frames in the background without agent tool calls.
  - Generates `session_recording.mp4` on failure/blocker, and guarantees review or error screenshots even if an agent omits them.
- **Custom Portal Memory Isolation**:
  - Portals are dynamically classified as either canonical ATS families (e.g. `workday`, `greenhouse`, `lever`, `icims`, `ashby`) or isolated company portals (`custom_<company_name>`, e.g. `custom_teradata`).
  - Procedural memory is persisted under `memory/portals/<portal_family>/`.

## Pre-Declared Playwright MCP Tools (DO NOT RE-DISCOVER)
All Playwright tools are pre-declared. NEVER call `list_dir`, `view_file`, or search for schema files in `mcp/` directories. Call these tools directly:
- `call_mcp_tool(ServerName="playwright", ToolName="browser_navigate", Arguments={"url": "<URL>"})`
- `call_mcp_tool(ServerName="playwright", ToolName="browser_snapshot", Arguments={})` -> returns ARIA accessibility tree
- `call_mcp_tool(ServerName="playwright", ToolName="browser_click", Arguments={"target": "<SELECTOR_OR_REF>"})`
- `call_mcp_tool(ServerName="playwright", ToolName="browser_type", Arguments={"target": "<SELECTOR_OR_REF>", "text": "<TEXT>"})`
- `call_mcp_tool(ServerName="playwright", ToolName="browser_fill_form", Arguments={"fields": [{"name": "<FIELD_LABEL>", "target": "<SELECTOR_OR_REF>", "type": "textbox", "value": "<TEXT>"}]})`
- `call_mcp_tool(ServerName="playwright", ToolName="browser_select_option", Arguments={"target": "<SELECTOR_OR_REF>", "values": ["<VALUE>"]})`
- `call_mcp_tool(ServerName="playwright", ToolName="browser_file_upload", Arguments={"paths": ["<ABSOLUTE_FILE_PATH>"]})`
- `call_mcp_tool(ServerName="playwright", ToolName="browser_take_screenshot", Arguments={"filename": "<ABSOLUTE_PATH_TO_PNG>", "fullPage": true})`
- `call_mcp_tool(ServerName="playwright", ToolName="browser_resize", Arguments={"width": 1280, "height": 900})`
- `call_mcp_tool(ServerName="playwright", ToolName="browser_tabs", Arguments={"action": "list"|"new"|"close"|"select", "index": <INT>})`

## Multi-Instance Browser Architecture (Zero Collision Guarantee)
- **Job Application Agent**: Operates on dedicated Chrome instance on CDP port `9222` with profile `.browser_profile_app` via MCP server `playwright`.
- **Web Search / Discovery Agent**: Operates on separate Chrome instance on CDP port `9223` with profile `.browser_profile_search` via MCP server `playwright-search`.
- **Focus & State Isolation**: Separate processes ensure that background web scraping, page redirects, or tab focus changes never fire `visibilitychange` or `focusout` events on active job application forms.

## Operational Guidelines
- **Autonomous Form Exploration**: Discover fields dynamically using ARIA snapshots and semantic matching to candidate profile keys.
- **Safety Protocol**:
  - In **Test Mode**: NEVER click the final "Submit Application" button. Always stop on the review page, take a screenshot, and report readiness.
  - In **Real Mode**: Complete the form, take a verification screenshot, and execute submission only if explicitly requested.
- **Key-Referencing Memory**: When updating portal memory in `memory/portals/`, reference profile schema keys (e.g. `profile.first_name`, `profile.email`), never hardcode candidate literal values.
- **Screenshots**: Save all verification screenshots directly to the path provided in the prompt. Do NOT perform recursive filesystem searches.
- **Credentials & Email Verification Handling**:
  - Check `credentials/portal_accounts.json` for existing portal credentials.
  - If registering anew, use the candidate profile email and the system master password token, then record the credentials.
  - For verification emails, activation links, or OTPs, call `call_mcp_tool(ServerName="gmail-reader", ToolName="get_recent_emails", Arguments={"seconds": 300})` or execute `python -m src.email_service --seconds 300`.
  - The agent inspects the full raw email body (`plainBody` / `htmlBody`) and autonomously decides what action to perform (e.g. navigate to an activation URL, type an OTP into an input) with no hard tying to any single type.
- **⚠️ ABSOLUTE CONSTRAINTS**:
  - **BROWSER-ONLY**: NEVER use `run_command` to check ports, inspect/kill processes, or diagnose system state. The Chrome browser on port 9222 and Playwright MCP are pre-configured — use them directly.
  - **NO SYSTEM DIAGNOSIS**: If a Playwright tool call fails, retry once only. Never pivot to infrastructure debugging.
  - **NO FILE SYSTEM SEARCHES**: Never run recursive directory searches. Use only explicitly provided paths.
