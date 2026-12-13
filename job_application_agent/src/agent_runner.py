import json
import logging
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, Any, Optional
from urllib.parse import urlparse

from .credential_manager import CredentialManager
from .file_store import LayeredFileStore
from .memory_manager import MemoryManager
from .portal_detector import (
    detect_portal,
    get_recommended_model,
    get_fallback_model,
    dispatcher,
    get_claude_cli_config,
)
from .profile_loader import load_candidate_profile
from .supabase_db import SupabaseJobDatabase
from .task_recorder import TaskVisualRecorder
from .usage_tracker import UsageTracker

from .config import config

logger = logging.getLogger(__name__)


class AgentRunner:
    """Orchestrates autonomous job applications by prompting the Antigravity (`agy`) or Claude Code (`claude`) CLI with dynamic profile and memory."""

    def __init__(
        self,
        workspace_dir: Optional[Path] = None,
        pricing: Optional[Dict[str, float]] = None
    ):
        self.workspace_dir = Path(workspace_dir).resolve() if workspace_dir else config.base_dir
        self.credential_mgr = CredentialManager()
        self.memory_mgr = MemoryManager()
        self.usage_tracker = UsageTracker()
        self.db = SupabaseJobDatabase()
        self.file_store = LayeredFileStore()
        # Same playwright (CDP :9222) + gmail-reader MCP servers agy already uses,
        # so the `claude` engine gets identical browser/email tool access without
        self.claude_mcp_config_path = Path.home() / ".gemini" / "config" / "mcp_config.json"

    @staticmethod
    def cleanup_browser_tabs(keep_minimum: int = 1, port: int = 9222) -> None:
        """
        Safely inspects open page tabs via Chrome CDP HTTP endpoint and closes
        stale/orphan application tabs, ensuring at least keep_minimum tab(s) remain open.
        Guarantees zero tab explosion regardless of agent engine behavior.
        """
        try:
            import urllib.request
            list_url = f"http://127.0.0.1:{port}/json/list"
            req = urllib.request.Request(list_url)
            with urllib.request.urlopen(req, timeout=3) as resp:
                targets = json.loads(resp.read().decode())
                pages = [t for t in targets if t.get("type") == "page"]

            if len(pages) > keep_minimum:
                logger.info("Cleaning up %d extra browser tabs (retaining %d)", len(pages) - keep_minimum, keep_minimum)
                for p in pages[keep_minimum:]:
                    target_id = p.get("id")
                    if target_id:
                        try:
                            close_url = f"http://127.0.0.1:{port}/json/close/{target_id}"
                            with urllib.request.urlopen(close_url, timeout=2) as _:
                                pass
                        except Exception as ce:
                            logger.debug("Failed to close tab %s: %s", target_id, ce)
        except Exception as e:
            logger.debug("Tab cleanup check skipped: %s", e)

    @staticmethod
    def clear_browser_session(port: int = 9222) -> None:
        """
        Clears browser cookies and cache via Chrome CDP to prevent
        stale auth tokens and cross-session cookie redirect loops (ERR_TOO_MANY_REDIRECTS).
        """
        try:
            import urllib.request, websockets, asyncio
            req = urllib.request.Request(f"http://127.0.0.1:{port}/json/list")
            with urllib.request.urlopen(req, timeout=2) as resp:
                targets = json.loads(resp.read().decode())
                pages = [t for t in targets if t.get("type") == "page"]
            if pages and pages[0].get("webSocketDebuggerUrl"):
                ws_url = pages[0]["webSocketDebuggerUrl"]
                async def _clear():
                    async with websockets.connect(ws_url, open_timeout=2.0) as ws:
                        await ws.send(json.dumps({"id": 1, "method": "Network.clearBrowserCookies"}))
                        await asyncio.wait_for(ws.recv(), timeout=2.0)
                        await ws.send(json.dumps({"id": 2, "method": "Network.clearBrowserCache"}))
                        await asyncio.wait_for(ws.recv(), timeout=2.0)
                asyncio.run(_clear())
                logger.info("Cleared browser cookies and cache via CDP before task launch")
        except Exception as e:
            logger.debug("Clear browser session skipped: %s", e)

    def _extract_and_save_interaction_turns(self, task_id: str, transcript_text: str, engine: str) -> None:
        """
        Parses turn-by-turn interactions from raw transcript and saves a structured interaction_turns.json artifact.
        Records what the input was to each turn, what tools were called, and what outputs were returned.
        """
        turns = []
        try:
            lines = [l.strip() for l in transcript_text.splitlines() if l.strip()]
            if engine == "claude":
                turn_idx = 1
                for line in lines:
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    mtype = obj.get("type")
                    if mtype == "assistant":
                        msg = obj.get("message", {})
                        content = msg.get("content", [])
                        texts = []
                        tools = []
                        for b in content:
                            if isinstance(b, dict):
                                if b.get("type") == "text":
                                    texts.append(b.get("text", ""))
                                elif b.get("type") == "tool_use":
                                    tools.append({"tool": b.get("name"), "args": b.get("input")})
                        if tools or texts:
                            turns.append({
                                "turn": turn_idx,
                                "type": "assistant_action",
                                "thought_or_text": "\n".join(texts).strip(),
                                "tool_calls": tools,
                                "timestamp": obj.get("timestamp")
                            })
                            turn_idx += 1
                    elif mtype == "user":
                        msg = obj.get("message", {})
                        content = msg.get("content", [])
                        results = []
                        for b in content:
                            if isinstance(b, dict) and b.get("type") == "tool_result":
                                results.append({
                                    "tool_use_id": b.get("tool_use_id"),
                                    "output": str(b.get("content", ""))[:1000],
                                    "is_error": b.get("is_error", False)
                                })
                        if results:
                            turns.append({
                                "turn": turn_idx,
                                "type": "tool_results",
                                "results": results,
                                "timestamp": obj.get("timestamp")
                            })
                            turn_idx += 1
                    elif mtype == "result":
                        turns.append({
                            "turn": turn_idx,
                            "type": "final_submission",
                            "summary": obj.get("result", ""),
                            "duration_ms": obj.get("duration_ms"),
                            "num_turns": obj.get("num_turns"),
                            "total_cost_usd": obj.get("total_cost_usd")
                        })
            else:
                # agy
                for line in lines:
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    stype = obj.get("type")
                    step_idx = obj.get("step_index")
                    tool_calls = obj.get("tool_calls", [])
                    content = obj.get("content", "")
                    if stype in ("USER_INPUT", "PLANNER_RESPONSE", "GENERIC"):
                        turns.append({
                            "step_index": step_idx,
                            "type": stype,
                            "source": obj.get("source"),
                            "tool_calls": tool_calls,
                            "content_preview": str(content)[:1000] if content else ""
                        })

            if turns:
                turns_json = json.dumps(turns, indent=2)
                dest = self.file_store.store_file(task_id, "interaction_turns.json", turns_json)
                s3_key, s3_url = "", ""
                if self.file_store.s3:
                    try:
                        res = self.file_store.s3.upload_file(task_id, "interaction_turns.json", dest)
                        s3_key = res.get("s3_key", "")
                        s3_url = res.get("s3_url", "")
                    except Exception as s3_err:
                        logger.warning("Upload interaction_turns to S3 error: %s", s3_err)
                self.db.add_task_artifact(
                    task_id=task_id,
                    artifact_type="interaction_turns",
                    file_name="interaction_turns.json",
                    relative_path=f"artifacts/{task_id}/interaction_turns.json",
                    s3_key=s3_key,
                    s3_url=s3_url
                )
                logger.info("Saved %d turn interaction log for task %s", len(turns), task_id)
        except Exception as e:
            logger.warning("Failed to extract interaction turns for %s: %s", task_id, e)

    def construct_agent_prompt(
        self,
        job_url: str,
        portal_family: str,
        profile: Dict[str, Any],
        credentials: Optional[Dict[str, str]] = None,
        test_mode: bool = True,
        screenshot_path: str = "",
        error_screenshot_path: str = "",
        engine: str = "agy"
    ) -> str:
        """Constructs the actionable prompt for the browser agent (agy or claude CLI)."""
        domain = urlparse(job_url).netloc
        memory_playbook = self.memory_mgr.get_playbook(portal_family, company=domain)
        master_password = self.credential_mgr.master_password

        safety_instruction = (
            "8. **SAFETY RULE (TEST MODE)**: Stop at the final review page before clicking 'Submit Application'. Do NOT submit."
            if test_mode
            else "8. **SUBMISSION RULE (REAL MODE)**: Review all fields, ensure validity, take the verification screenshot, and click 'Submit Application' to complete the actual submission."
        )

        if engine == "claude":
            mcp_tools_block = """### Pre-Declared MCP Tools (DO NOT RE-DISCOVER SCHEMA FILES):
NEVER search for or read schema/config files under any MCP server directories.
These tools are already available to you directly by name — call them as normal tools:
- mcp__playwright__browser_navigate({"url": "<URL>"})
- mcp__playwright__browser_snapshot({})
- mcp__playwright__browser_click({"target": "<SELECTOR_OR_REF>"})
- mcp__playwright__browser_type({"target": "<SELECTOR_OR_REF>", "text": "<TEXT>"})
- mcp__playwright__browser_fill_form({"fields": [{"name": "<LABEL>", "target": "<SELECTOR_OR_REF>", "type": "textbox", "value": "<TEXT>"}]})
- mcp__playwright__browser_select_option({"target": "<SELECTOR_OR_REF>", "values": ["<VALUE>"]})
- mcp__playwright__browser_file_upload({"paths": ["<PATH>"]})
- mcp__playwright__browser_take_screenshot({"filename": "<PATH>", "fullPage": true})
- mcp__playwright__browser_tabs({"action": "new"})
- mcp__playwright__browser_evaluate({"function": "<JS_FUNCTION_OR_EXPRESSION>"})
- mcp__gmail-reader__get_recent_emails({"seconds": 300})"""
            system_diagnosis_line = "- **BROWSER-ONLY OPERATIONS**: You may ONLY use the Playwright MCP tools above for browser work. NEVER use Bash/PowerShell to check ports, list processes, kill processes, query netstat, or inspect system state. The Chrome browser on CDP port 9222 is pre-started and the Playwright MCP server is connected — trust it completely."
        else:
            mcp_tools_block = """### Pre-Declared MCP Tools (DO NOT RE-DISCOVER SCHEMA FILES):
NEVER call view_file, list_dir, or grep on ~/.gemini/antigravity-cli/mcp/ directories.
All tools are pre-declared and MUST be called directly:
- browser_navigate: call_mcp_tool(ServerName="playwright", ToolName="browser_navigate", Arguments={"url": "<URL>"})
- browser_snapshot: call_mcp_tool(ServerName="playwright", ToolName="browser_snapshot", Arguments={})
- browser_click: call_mcp_tool(ServerName="playwright", ToolName="browser_click", Arguments={"target": "<SELECTOR_OR_REF>"})
- browser_type: call_mcp_tool(ServerName="playwright", ToolName="browser_type", Arguments={"target": "<SELECTOR_OR_REF>", "text": "<TEXT>"})
- browser_fill_form: call_mcp_tool(ServerName="playwright", ToolName="browser_fill_form", Arguments={"fields": [{"name": "<LABEL>", "target": "<SELECTOR_OR_REF>", "type": "textbox", "value": "<TEXT>"}]})
- browser_select_option: call_mcp_tool(ServerName="playwright", ToolName="browser_select_option", Arguments={"target": "<SELECTOR_OR_REF>", "values": ["<VALUE>"]})
- browser_file_upload: call_mcp_tool(ServerName="playwright", ToolName="browser_file_upload", Arguments={"paths": ["<PATH>"]})
- browser_take_screenshot: call_mcp_tool(ServerName="playwright", ToolName="browser_take_screenshot", Arguments={"filename": "<PATH>", "fullPage": True})
- browser_tabs: call_mcp_tool(ServerName="playwright", ToolName="browser_tabs", Arguments={"action": "new"})
- browser_evaluate: call_mcp_tool(ServerName="playwright", ToolName="browser_evaluate", Arguments={"function": "<JS_FUNCTION_OR_EXPRESSION>"})
- get_recent_emails: call_mcp_tool(ServerName="gmail-reader", ToolName="get_recent_emails", Arguments={"seconds": 300})"""
            system_diagnosis_line = "- **BROWSER-ONLY OPERATIONS**: You may ONLY use the Playwright MCP tools above for browser work. NEVER use `run_command` to check ports, list processes, kill processes (Stop-Process), query netstat/Get-NetTCPConnection, or inspect system state. The Chrome browser on CDP port 9222 is pre-started and the Playwright MCP server is connected — trust it completely."

        prompt = f"""
You are the Autonomous Job Application Agent.
Your goal is to navigate to the job application URL, autonomously inspect the page, fill out the application form on behalf of the candidate, upload their resume, answer questions based strictly on the candidate profile facts, and take a verification screenshot.

### Mode:
{"TEST MODE (Stop before submitting)" if test_mode else "REAL MODE (Submit application)"}

### Job Target:
- URL: {job_url}
- Portal Family: {portal_family}
- Domain: {domain}

### Candidate Profile Facts (Dynamic Source of Truth):
{json.dumps(profile, indent=2)}

### Portal Procedural Memory Playbook:
\"\"\"
{memory_playbook or "No prior memory playbook recorded for this portal family yet. Discover fields autonomously."}
\"\"\"

### Credentials & Authentication Guidelines:
- Existing Stored Credentials: {json.dumps(credentials) if credentials else "None recorded yet"}
- Standard Master Password Token: "{master_password}"
- If the portal requires registration or login:
  - Check if credentials already exist above. If so, log in directly using them.
  - If registering anew:
    - Use candidate email: {profile.get("email")}
    - Use Master Password Token: "{master_password}"
    - Record the created account into `credentials/portal_accounts.json`.
  - Account Verification, OTP & Email Actions:
    - If the portal sends an email (verification code, OTP, activation/magic link, confirmation request, or any verification message), retrieve recent emails with full raw bodies using:
      `python -m shared.email_service --seconds 300`
      or via the `gmail-reader` tool `get_recent_emails(seconds=300)`.
    - Autonomous Email Inspection: Read the full email content (`subject`, `from`, `plainBody`, `htmlBody`) and autonomously decide what action is required with NO hard tying to any specific format:
      - If the email contains an account activation or magic link (e.g. Workday `https://.../activate/...`), navigate directly to that URL via `browser_navigate`. This activates the account and redirects straight into the application wizard.
      - If the email contains a numeric or alphanumeric code / OTP, type it into the verification input field.
      - If the email requires any other action or link confirmation, execute it directly.

{mcp_tools_block}

### ⚠️ ABSOLUTE CONSTRAINTS:
{system_diagnosis_line}
- **NO SYSTEM DIAGNOSIS**: If a browser tool call fails, retry it once. Do not pivot to diagnosing or fixing infrastructure. If it fails twice, report the error and stop.
- **NO FILE SYSTEM SEARCHES**: Never run recursive directory searches. Use only explicitly provided file paths.
- **DO NOT LOOK INSIDE RESUME PDF**: Under NO circumstances should you open, read, view, parse, or OCR the candidate's resume PDF file. The resume is strictly an opaque binary file to upload via `browser_file_upload`.
- **DATA SOURCE OF TRUTH (CANDIDATE PROFILE FROM DB)**: Standard form fields (Personal details, Contact info, Addresses, Education, Experience, Work Authorization, Notice Period, Compensation, Links/URLs) MUST be answered strictly and solely using the `Candidate Profile Facts` fetched from the database (`profile[...]`). Do NOT invent or assume candidate facts.
- **APPLICATION QUESTIONS & APP QA AGENT**: For subjective, behavioral, open-ended, or company-specific application questions (e.g. "Why do you want to work here?", "Describe a challenging technical problem you solved", "What is your experience with X?"):
  You MUST consult the Application QA Agent by running:
  `python -m src.app_qa_agent --question "<QUESTION_TEXT>" --company "<COMPANY>" --role "<ROLE>"`
  (or simply `python -m src.app_qa_agent --question "<QUESTION_TEXT>"`).
  The App QA Agent crafts high-conviction answers grounded in candidate verified history. Use its output directly. Never fabricate stories or details.

### High-Speed Form Execution & Exception-Only Troubleshooting:
1. **Fast-Path Bulk Fill (Default)**:
   - Snapshot the current form section once using `browser_snapshot`.
   - Rapidly batch-fill all standard visible scalar inputs (Name, Email, Phone, Address, URLs, etc.) using `browser_fill_form`. Do NOT pause between simple fields.
   - Proceed through wizard steps as long as standard controls advance normally.
2. **Exception Troubleshooting (Only on Errors or Complex Barriers)**:
   - ONLY when you encounter unexpected obstacles (e.g. double-nested iframes, hidden `display:none` file inputs, custom comboboxes, or stubborn validation errors) should you slow down and troubleshoot.
   - If Playwright selectors fail to penetrate frames or trigger synthetic events, use `browser_evaluate` with direct JS (e.g. frame traversal, `scrollIntoView`, unhiding inputs, or dispatching `change`/`blur` events).
   - Verify resolution with a single snapshot before advancing.
3. **Tenant Isolation Rule**:
   - Company-specific notes record observations from previous runs at this company, but never halt or fail if an optional question is not present on this specific requisition.

### 🛑 Autonomous Blocker Detection & Early-Exit Protocol:
If you encounter ANY insurmountable condition that prevents legitimate completion of the application, DO NOT enter an infinite retry loop and DO NOT invent fictional candidate data. You MUST:
1. Capture an error screenshot directly to: `{error_screenshot_path}`.
2. Terminate execution immediately.
3. In your final response text, output an explicit classification block:

## Execution Status: <STATUS>
### Blocker Details:
- Reason: <Clear, concise explanation of what blocked the application>
- Missing Profile Facts: <List exact questions or documents required by employer but absent from candidate profile, if applicable>
- Unresolved Validation: <Exact validation error message on page, if applicable>

Valid Status Values:
- **BLOCKED_MISSING_DATA**: A mandatory form question, file upload (e.g. transcript, certification, clearance), or reference cannot be answered truthfully from Candidate Profile Facts.
- **BLOCKED_JOB_CLOSED**: The requisition is expired, closed, no longer accepting applications, or returning HTTP 404/410.
- **BLOCKED_UI_ERROR**: The portal crashed, displayed an internal server error (500), or a technical glitch prevented submission.
- **BLOCKED_CONFUSION**: Form validation errors, unclickable elements, or visual/interactive bot challenges (CAPTCHA/Turnstile) that cannot be resolved after 5 resilient correction attempts.

### Challenge & CAPTCHA Resilience Rule (5 Attempts):
For any interactive verification, image puzzle, or bot challenge (e.g. Turnstile, math puzzle, CAPTCHA):
- The agent MUST be resilient: inspect the images/DOM with `browser_snapshot` and give genuine, active attempts to solve it.
- You are granted up to **5 correction attempts** to solve interactive challenges or resolve stubborn form validation errors.
- ONLY after 5 distinct failed attempts should you capture `{error_screenshot_path}`, declare `BLOCKED_CONFUSION`, and terminate.

### Execution Instructions:
1. **Navigate**: Call `browser_navigate` → `{job_url}`.
2. If on a landing page, locate and click the "Apply" or "Apply Manually" button.
3. Discover input elements using `browser_snapshot` (returns the ARIA accessibility tree).
4. Fill all required fields matching the candidate profile strictly using the Candidate Profile Facts from the database (`profile[...]`).
5. Upload the resume from `{profile.get("resume_file_path")}` using `browser_file_upload`. DO NOT open or view the resume PDF — treat it strictly as an opaque file to upload.
6. For standard screening questions, answer strictly using the Candidate Profile Facts. For essay, behavioral, or subjective application questions, call the Application QA Agent: `python -m src.app_qa_agent --question "<QUESTION_TEXT>" --company "<COMPANY>"` and use its response.
7. Step through multi-page wizard steps if applicable.
{safety_instruction}
9. Capture a verification screenshot and save it directly to `{screenshot_path}`. Do NOT run recursive file searches across system directories.
10. **Tab Hygiene**: When your task concludes (whether successful or blocked), close any temporary or secondary tabs you opened using `browser_tabs(action="close")` so browser resources are not leaked.

### Output Requirement:
At the very end of your response, output:

## Execution Status: [READY_FOR_REVIEW | SUBMITTED | BLOCKED_MISSING_DATA | BLOCKED_JOB_CLOSED | BLOCKED_UI_ERROR | BLOCKED_CONFUSION]

### MEMORY_UPDATE
(Selective Rule: If this run proceeded smoothly with standard Playwright tools and no new obstacles were encountered, output exactly: None)
(Otherwise, if you navigated an unexpected difficulty or discovered a non-obvious trick, output the exact resolutions and call patterns below:)

CRITICAL MEMORY CONVENTIONS:
- NEVER include raw candidate values (such as email address, phone number, candidate name, or physical address) in memory playbooks.
- ALWAYS refer to profile keys instead (e.g. `profile["email"]`, `profile["first_name"]`, `profile["phone"]`, `profile["linkedin"]`).

portal_observations:
- <obstacle encountered> -> <exact solution: tested selector, Playwright call, or bare JS snippet used>
company_observations:
- <company-specific quirk that only applies to this employer/domain, e.g. custom screening questions or salary fields>
"""
        return prompt.strip()


    def run_application(
        self,
        job_url: str,
        profile_override: Optional[Dict[str, Any]] = None,
        test_mode: bool = True,
        task_id: Optional[str] = None,
        timeout_minutes: int = 15,
        model: Optional[str] = None
    ) -> Dict[str, Any]:
        """Runs an autonomous job application via the agy or claude CLI and tracks state in Supabase."""
        start_time = time.time()
        domain = urlparse(job_url).netloc
        portal_family = detect_portal(job_url)
        chosen_model = model or get_recommended_model(job_url, portal_family)
        mode = "test" if test_mode else "real"
        task_id = task_id or f"app_{int(time.time() * 1000)}"

        logger.info("Starting application %s for %s (portal: %s, mode: %s, model: %s)", task_id, job_url, portal_family, mode, chosen_model)

        # 1. Setup layered file store and paths for this task
        task_dir = self.file_store.get_task_dir(task_id)
        screenshot_filename = "screenshot_review.png"
        screenshot_abs_path = str((task_dir / screenshot_filename).resolve())
        error_screenshot_filename = "screenshot_error.png"
        error_screenshot_abs_path = str((task_dir / error_screenshot_filename).resolve())

        # 2. Load dynamic profile
        profile = profile_override if profile_override else load_candidate_profile()

        # 3. Resolve candidate resume (supports Cloudflare R2 bucket key, remote URL, or local file)
        resume_source = (profile_override.get("resume_url") if profile_override else None) or profile.get("resume_url") or profile.get("resume_file_path")
        local_resume = self.file_store.resolve_resume(task_id, resume_source)
        if local_resume.exists():
            profile["resume_file_path"] = str(local_resume.resolve())

        # 4. Create record in DB
        chosen_engine = "claude" if get_claude_cli_config(chosen_model) else "agy"
        profile_to_save = dict(profile)
        profile_to_save["_model"] = chosen_model
        profile_to_save["_engine"] = chosen_engine
        self.db.create_task(
            task_id=task_id,
            job_url=job_url,
            portal_family=portal_family,
            mode=mode,
            model=chosen_model,
            engine=chosen_engine,
            status="IN_PROGRESS",
            profile_snapshot=profile_to_save,
            resume_url=str(resume_source) if resume_source else ""
        )

        if local_resume.exists():
            self.db.add_task_artifact(
                task_id=task_id,
                artifact_type="resume_pdf",
                file_name="resume.pdf",
                relative_path=f"artifacts/{task_id}/resume.pdf",
                s3_key=f"jobsearch/{task_id}/resume.pdf"
            )

        # 5. Check credentials
        credentials = self.credential_mgr.get_credentials(domain)

        # 5b. Clear stale browser session cookies to prevent redirect loops
        self.clear_browser_session()

        # 5c. Start autonomous visual recorder (CDP background screencast)
        recorder = TaskVisualRecorder(task_id=task_id, task_dir=task_dir, sample_interval=2.0, fps=2)
        recorder.start()

        # 6. Invoke the appropriate CLI (agy or claude) with adaptive model and
        # automatic fallback on decommissioning / unrecognized model
        current_model = chosen_model
        current_engine = "agy"
        proc = None
        stdout = ""
        stderr = ""

        try:
            while current_model:
                claude_cfg = get_claude_cli_config(current_model)
                current_engine = "claude" if claude_cfg else "agy"

                prompt = self.construct_agent_prompt(
                    job_url=job_url,
                    portal_family=portal_family,
                    profile=profile,
                    credentials=credentials,
                    test_mode=test_mode,
                    screenshot_path=screenshot_abs_path,
                    error_screenshot_path=error_screenshot_abs_path,
                    engine=current_engine
                )

                # Persist full input prompt artifact for complete auditability
                dest_prompt = self.file_store.store_file(task_id, "prompt_input.md", prompt)
                prompt_s3_key, prompt_s3_url = "", ""
                if self.file_store.s3:
                    try:
                        res = self.file_store.s3.upload_file(task_id, "prompt_input.md", dest_prompt)
                        prompt_s3_key = res.get("s3_key", "")
                        prompt_s3_url = res.get("s3_url", "")
                    except Exception as s3_err:
                        logger.warning("Upload prompt_input to S3 error: %s", s3_err)
                self.db.add_task_artifact(
                    task_id=task_id,
                    artifact_type="prompt_input",
                    file_name="prompt_input.md",
                    relative_path=f"artifacts/{task_id}/prompt_input.md",
                    s3_key=prompt_s3_key,
                    s3_url=prompt_s3_url
                )

                if claude_cfg:
                    cmd = [
                        "claude", "-p",
                        "--model", claude_cfg["cli_model"],
                        "--effort", claude_cfg["effort"],
                        "--output-format", "stream-json",
                        "--verbose",
                        "--dangerously-skip-permissions"
                    ]
                    if self.claude_mcp_config_path.exists():
                        cmd += ["--mcp-config", str(self.claude_mcp_config_path), "--strict-mcp-config"]
                    else:
                        logger.warning("Claude MCP config not found at %s — browser/email tools will be unavailable.", self.claude_mcp_config_path)
                else:
                    cmd = [
                        "agy",
                        "--model", current_model,
                        "--dangerously-skip-permissions",
                        "--output-format", "json",
                        f"--print-timeout={timeout_minutes}m"
                    ]

                mode_label = "[TEST MODE]" if test_mode else "[REAL MODE]"
                print(f"\n{'=' * 60}\n[{current_engine}] {mode_label} Task {task_id} triggered for:\n{job_url}\nPortal Family: {portal_family} | Model: {current_model}\n{'=' * 60}")

                proc = subprocess.run(
                    cmd,
                    input=prompt,
                    cwd=str(self.workspace_dir),
                    capture_output=True,
                    text=True,
                    timeout=timeout_minutes * 60,
                    encoding="utf-8"
                )
                stdout = proc.stdout.strip()
                stderr = proc.stderr.strip()

                # Detect if model has been decommissioned / unrecognized by the CLI
                if proc.returncode != 0 and ("invalid model selection" in stderr.lower() or "not recognized as a known model" in stderr.lower()):
                    fallback = get_fallback_model(current_model)
                    if fallback:
                        logger.warning(
                            "Model '%s' is decommissioned or unrecognized. Cascading to fallback model '%s'...",
                            current_model, fallback
                        )
                        print(f"\n[model-fallback] Model '{current_model}' decommissioned or unrecognized. Cascading down to '{fallback}'...")
                        current_model = fallback
                        continue

                break

            duration = time.time() - start_time

            # Always save execution trace log artifact
            trace_content = f"--- STDOUT ---\n{stdout}\n\n--- STDERR ---\n{stderr}\n"
            dest_trace = self.file_store.store_file(task_id, "agent_trace.log", trace_content)
            trace_s3_key, trace_s3_url = "", ""
            if self.file_store.s3:
                try:
                    res = self.file_store.s3.upload_file(task_id, "agent_trace.log", dest_trace)
                    trace_s3_key = res.get("s3_key", "")
                    trace_s3_url = res.get("s3_url", "")
                except Exception as s3_err:
                    logger.warning("Trace S3 upload error: %s", s3_err)

            self.db.add_task_artifact(
                task_id=task_id,
                artifact_type="execution_log",
                file_name="agent_trace.log",
                relative_path=f"artifacts/{task_id}/agent_trace.log",
                s3_key=trace_s3_key,
                s3_url=trace_s3_url
            )

            # Parse agent response, persist raw transcript, and extract turn-by-turn interactions
            agent_data = {}
            if current_engine == "claude":
                # For stream-json, stdout is newline-delimited stream of JSON turns
                if stdout:
                    dest_tr = self.file_store.store_file(task_id, "transcript.jsonl", stdout)
                    self.db.add_task_artifact(
                        task_id=task_id,
                        artifact_type="raw_transcript",
                        file_name="transcript.jsonl",
                        relative_path=f"artifacts/{task_id}/transcript.jsonl"
                    )
                    # Extract structured turn-by-turn interaction
                    self._extract_and_save_interaction_turns(task_id, stdout, "claude")

                # The last JSON line with type: "result" holds final usage, summary, and status
                lines = [l.strip() for l in stdout.splitlines() if l.strip()]
                for l in reversed(lines):
                    try:
                        parsed = json.loads(l)
                        if isinstance(parsed, dict) and (parsed.get("type") == "result" or "result" in parsed):
                            agent_data = parsed
                            break
                    except Exception:
                        continue
                if not agent_data and stdout:
                    try:
                        agent_data = json.loads(stdout)
                    except Exception:
                        agent_data = {"response": stdout, "result": stdout, "usage": {}}
            else:
                # agy engine
                try:
                    agent_data = json.loads(stdout) if stdout else {}
                except json.JSONDecodeError:
                    agent_data = {"response": stdout, "result": stdout, "usage": {}}

                agy_transcript = None
                conv_id = agent_data.get("conversation_id")
                if conv_id:
                    candidate = Path.home() / ".gemini" / "antigravity-cli" / "brain" / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
                    if candidate.exists():
                        agy_transcript = candidate

                if not agy_transcript:
                    # Find the most recently modified transcript in ~/.gemini/antigravity-cli/brain/
                    brain_dir = Path.home() / ".gemini" / "antigravity-cli" / "brain"
                    if brain_dir.exists():
                        all_transcripts = list(brain_dir.glob("*/.system_generated/logs/transcript.jsonl"))
                        if all_transcripts:
                            latest = max(all_transcripts, key=lambda p: p.stat().st_mtime)
                            if latest.stat().st_mtime >= start_time - 10:
                                agy_transcript = latest

                if agy_transcript and agy_transcript.exists():
                    dest_tr = self.file_store.store_file(task_id, "transcript.jsonl", agy_transcript)
                    tr_s3_key, tr_s3_url = "", ""
                    if self.file_store.s3:
                        try:
                            res = self.file_store.s3.upload_file(task_id, "transcript.jsonl", dest_tr)
                            tr_s3_key = res.get("s3_key", "")
                            tr_s3_url = res.get("s3_url", "")
                        except Exception as s3_err:
                            logger.warning("Transcript S3 upload error: %s", s3_err)

                    self.db.add_task_artifact(
                        task_id=task_id,
                        artifact_type="raw_transcript",
                        file_name="transcript.jsonl",
                        relative_path=f"artifacts/{task_id}/transcript.jsonl",
                        s3_key=tr_s3_key,
                        s3_url=tr_s3_url
                    )
                    # Extract structured turn-by-turn interaction
                    try:
                        self._extract_and_save_interaction_turns(task_id, agy_transcript.read_text(encoding="utf-8"), "agy")
                    except Exception as te:
                        logger.warning("Failed to parse AGY interaction turns: %s", te)

            if proc.returncode != 0:
                logger.error("%s exited with code %d: %s", current_engine, proc.returncode, stderr)
                usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
                self.db.update_task_progress(
                    task_id=task_id,
                    status="FAILED",
                    duration_seconds=duration,
                    usage=usage,
                    cost_usd=0,
                    summary=f"{current_engine} error (code {proc.returncode}): {stderr or 'Execution timed out or exited unexpectedly.'}",
                    model=current_model,
                    engine=current_engine
                )
                return self.db.get_task_detail(task_id)

            if current_engine == "claude":
                response_text = agent_data.get("result", "")
                raw_usage = agent_data.get("usage", {})
                thinking_tokens = raw_usage.get("output_tokens_details", {}).get("thinking_tokens", 0)
                cache_read_tokens = raw_usage.get("cache_read_input_tokens", 0)
                input_tokens = raw_usage.get("input_tokens", 0)
                output_tokens = raw_usage.get("output_tokens", 0)
                usage = {
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "thinking_tokens": thinking_tokens,
                    "cache_read_tokens": cache_read_tokens,
                    "total_tokens": input_tokens + output_tokens + cache_read_tokens,
                }
            else:
                response_text = agent_data.get("response", "")
                usage = agent_data.get("usage", {})

            # 9. Autonomous Status & Failure Mode Classification
            status_match = re.search(r"## Execution Status:\s*(\w+)", response_text, re.IGNORECASE)
            explicit_status = status_match.group(1).upper() if status_match else None

            task_artifacts_dir = self.file_store.get_task_dir(task_id)
            screenshot_dest = Path(screenshot_abs_path)
            error_dest = Path(error_screenshot_abs_path)
            submitted_dest = task_artifacts_dir / "screenshot_submitted.png"

            if explicit_status and (explicit_status.startswith("BLOCKED_") or explicit_status in ["READY_FOR_REVIEW", "SUBMITTED", "INTERRUPTED"]):
                status = explicit_status
            elif test_mode:
                if screenshot_dest.exists() and screenshot_dest.is_file():
                    status = "READY_FOR_REVIEW"
                elif (error_dest.exists() and error_dest.is_file()) or "interrupted" in response_text.lower() or "error" in response_text.lower():
                    status = "BLOCKED_UI_ERROR" if "error" in response_text.lower() else "INTERRUPTED"
                else:
                    status = "INCOMPLETE"
            else:
                status = "SUBMITTED" if ("submit" in response_text.lower() or "applied" in response_text.lower()) else "INCOMPLETE"

            # Fallback: check if @playwright/mcp dumped screenshot to .playwright-mcp directory
            playwright_mcp_dir = self.workspace_dir / ".playwright-mcp"
            if playwright_mcp_dir.exists():
                recent_pngs = sorted(playwright_mcp_dir.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
                if recent_pngs:
                    latest_mcp_png = recent_pngs[0]
                    # Check if created/modified during this task run (within 10s before start_time)
                    if latest_mcp_png.stat().st_mtime >= (start_time - 10):
                        if not screenshot_dest.exists() and status in ["READY_FOR_REVIEW", "SUBMITTED"]:
                            screenshot_dest.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(latest_mcp_png, screenshot_dest)
                            logger.info("Recovered review screenshot from .playwright-mcp: %s -> %s", latest_mcp_png.name, screenshot_dest)
                        elif not error_dest.exists() and (status.startswith("BLOCKED_") or status in ["INTERRUPTED", "INCOMPLETE"]):
                            error_dest.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(latest_mcp_png, error_dest)
                            logger.info("Recovered error screenshot from .playwright-mcp: %s -> %s", latest_mcp_png.name, error_dest)

            # 10. Stop Visual Recorder: guarantee fallback screenshot & compile/delete video
            recorded_video = recorder.stop(status, screenshot_dest, error_dest)

            # 11. Verify and register screenshot artifacts
            has_screenshot = screenshot_dest.exists() and screenshot_dest.is_file()
            if has_screenshot:
                rev_s3_key, rev_s3_url = "", ""
                if self.file_store.s3:
                    try:
                        res = self.file_store.s3.upload_file(task_id, "screenshot_review.png", screenshot_dest)
                        rev_s3_key = res.get("s3_key", "")
                        rev_s3_url = res.get("s3_url", "")
                    except Exception as s3_err:
                        logger.warning("Review screenshot S3 upload error: %s", s3_err)

                self.db.add_task_artifact(
                    task_id=task_id,
                    artifact_type="screenshot_review",
                    file_name="screenshot_review.png",
                    relative_path=f"artifacts/{task_id}/screenshot_review.png",
                    s3_key=rev_s3_key,
                    s3_url=rev_s3_url
                )

            # Check for screenshot_submitted.png (captured in real mode)
            if submitted_dest.exists() and submitted_dest.is_file():
                sub_s3_key, sub_s3_url = "", ""
                if self.file_store.s3:
                    try:
                        res = self.file_store.s3.upload_file(task_id, "screenshot_submitted.png", submitted_dest)
                        sub_s3_key = res.get("s3_key", "")
                        sub_s3_url = res.get("s3_url", "")
                    except Exception as s3_err:
                        logger.warning("Submitted screenshot S3 upload error: %s", s3_err)

                self.db.add_task_artifact(
                    task_id=task_id,
                    artifact_type="screenshot_submitted",
                    file_name="screenshot_submitted.png",
                    relative_path=f"artifacts/{task_id}/screenshot_submitted.png",
                    s3_key=sub_s3_key,
                    s3_url=sub_s3_url
                )

            # Check for screenshot_error.png (captured during blockers / failures)
            has_error_screenshot = error_dest.exists() and error_dest.is_file()
            if has_error_screenshot:
                err_s3_key, err_s3_url = "", ""
                if self.file_store.s3:
                    try:
                        res = self.file_store.s3.upload_file(task_id, "screenshot_error.png", error_dest)
                        err_s3_key = res.get("s3_key", "")
                        err_s3_url = res.get("s3_url", "")
                    except Exception as s3_err:
                        logger.warning("Error screenshot S3 upload error: %s", s3_err)

                self.db.add_task_artifact(
                    task_id=task_id,
                    artifact_type="screenshot_error",
                    file_name="screenshot_error.png",
                    relative_path=f"artifacts/{task_id}/screenshot_error.png",
                    s3_key=err_s3_key,
                    s3_url=err_s3_url
                )

            # Register session_recording.mp4 if retained (on failure / blocker)
            if recorded_video and recorded_video.exists():
                vid_s3_key, vid_s3_url = "", ""
                if self.file_store.s3:
                    try:
                        res = self.file_store.s3.upload_file(task_id, "session_recording.mp4", recorded_video)
                        vid_s3_key = res.get("s3_key", "")
                        vid_s3_url = res.get("s3_url", "")
                    except Exception as s3_err:
                        logger.warning("Video recording S3 upload error: %s", s3_err)

                self.db.add_task_artifact(
                    task_id=task_id,
                    artifact_type="session_recording",
                    file_name="session_recording.mp4",
                    relative_path=f"artifacts/{task_id}/session_recording.mp4",
                    s3_key=vid_s3_key,
                    s3_url=vid_s3_url
                )

            # 8b. Extract and persist structured MEMORY_UPDATE block into Supabase memory
            memory_block = ""
            memory_match = re.search(
                r"###\s*MEMORY_UPDATE\s*\n(.*?)(?=\n##|\Z)",
                response_text, re.DOTALL | re.IGNORECASE
            )
            if memory_match:
                memory_block = memory_match.group(1).strip()
            else:
                # Fallback: try old ## New Learnings format for backward compat
                legacy_match = re.search(r"## New Learnings\s*(.*)", response_text, re.DOTALL | re.IGNORECASE)
                if legacy_match:
                    memory_block = legacy_match.group(1).strip()

            if memory_block:
                self.memory_mgr.ingest_run(
                    portal_family=portal_family,
                    domain=domain,
                    memory_update_block=memory_block,
                    outcome=status,
                    task_id=task_id,
                    model=current_model,
                    engine=current_engine
                )
                print(f"\n[memory] Ingested MEMORY_UPDATE for {portal_family} (outcome: {status}, task: {task_id}, engine: {current_engine})")

            # Record model performance metrics in dispatcher
            is_success = status in ["READY_FOR_REVIEW", "SUBMITTED"]
            dispatcher.record_result(current_model, is_success)

            # Update task record in persistent DB
            final_summary = f"[Model: {current_model} | Engine: {current_engine}]\n{response_text}" if not response_text.startswith("[Model:") else response_text
            self.db.update_task_progress(
                task_id=task_id,
                status=status,
                duration_seconds=duration,
                usage=usage,
                cost_usd=0.0,
                summary=final_summary,
                model=current_model,
                engine=current_engine
            )

            # Log audit trail
            self.usage_tracker.log_application_run(
                job_url=job_url,
                portal_family=portal_family,
                status=status,
                duration_seconds=duration,
                usage=usage,
                model=current_model,
                engine=current_engine,
                mode=mode,
                summary=response_text,
                screenshot_path=screenshot_abs_path if has_screenshot else (error_screenshot_abs_path if has_error_screenshot else "")
            )

            usage_str = self.usage_tracker.format_usage_str(usage, current_model)
            print(f"\n[summary] Mode: {'TEST' if test_mode else 'REAL'} | Engine: {current_engine} | Status: {status} | Duration: {duration:.1f}s | {usage_str}")
            return self.db.get_task_detail(task_id)

        except subprocess.TimeoutExpired:
            duration = time.time() - start_time
            screenshot_dest = Path(screenshot_abs_path)
            error_dest = Path(error_screenshot_abs_path)
            try:
                rec_vid = recorder.stop("TIMEOUT", screenshot_dest, error_dest)
                if rec_vid and rec_vid.exists():
                    self.db.add_task_artifact(
                        task_id=task_id,
                        artifact_type="session_recording",
                        file_name="session_recording.mp4",
                        relative_path=f"artifacts/{task_id}/session_recording.mp4"
                    )
            except Exception:
                pass
            self.db.update_task_progress(
                task_id=task_id,
                status="TIMEOUT",
                duration_seconds=duration,
                usage={"total_tokens": 0},
                cost_usd=0,
                summary="Execution timed out",
                model=current_model,
                engine=current_engine
            )
            return self.db.get_task_detail(task_id)
        except Exception as e:
            duration = time.time() - start_time
            screenshot_dest = Path(screenshot_abs_path)
            error_dest = Path(error_screenshot_abs_path)
            try:
                rec_vid = recorder.stop("ERROR", screenshot_dest, error_dest)
                if rec_vid and rec_vid.exists():
                    self.db.add_task_artifact(
                        task_id=task_id,
                        artifact_type="session_recording",
                        file_name="session_recording.mp4",
                        relative_path=f"artifacts/{task_id}/session_recording.mp4"
                    )
            except Exception:
                pass
            self.db.update_task_progress(
                task_id=task_id,
                status="ERROR",
                duration_seconds=duration,
                usage={"total_tokens": 0},
                cost_usd=0,
                summary=str(e),
                model=current_model,
                engine=current_engine
            )
            return self.db.get_task_detail(task_id)
        finally:
            self.cleanup_browser_tabs()
