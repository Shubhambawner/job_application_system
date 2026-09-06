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
from .portal_detector import detect_portal, get_recommended_model, get_fallback_model, dispatcher
from .profile_loader import load_candidate_profile
from .supabase_db import SupabaseJobDatabase
from .usage_tracker import UsageTracker

logger = logging.getLogger(__name__)


class AgentRunner:
    """Orchestrates autonomous job applications by prompting the Antigravity (agy) CLI with dynamic profile and memory."""

    def __init__(
        self,
        workspace_dir: Optional[Path] = None,
        pricing: Optional[Dict[str, float]] = None
    ):
        self.workspace_dir = workspace_dir or Path(__file__).resolve().parent.parent
        self.credential_mgr = CredentialManager()
        self.memory_mgr = MemoryManager()
        self.usage_tracker = UsageTracker()
        self.db = SupabaseJobDatabase()
        self.file_store = LayeredFileStore()

    def construct_agent_prompt(
        self,
        job_url: str,
        portal_family: str,
        profile: Dict[str, Any],
        credentials: Optional[Dict[str, str]] = None,
        test_mode: bool = True,
        screenshot_path: str = "",
        error_screenshot_path: str = ""
    ) -> str:
        """Constructs the actionable prompt for the agy CLI browser agent."""
        domain = urlparse(job_url).netloc
        memory_playbook = self.memory_mgr.get_playbook(portal_family, company=domain)
        master_password = self.credential_mgr.master_password

        safety_instruction = (
            "8. **SAFETY RULE (TEST MODE)**: Stop at the final review page before clicking 'Submit Application'. Do NOT submit."
            if test_mode
            else "8. **SUBMISSION RULE (REAL MODE)**: Review all fields, ensure validity, take the verification screenshot, and click 'Submit Application' to complete the actual submission."
        )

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

### Portal Permanent Memory Playbook:
\"\"\"
{memory_playbook}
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
      `python -m src.email_service --seconds 300`
      or via the `gmail-reader` tool `get_recent_emails(seconds=300)`.
    - Autonomous Email Inspection: Read the full email content (`subject`, `from`, `plainBody`, `htmlBody`) and autonomously decide what action is required with NO hard tying to any specific format:
      - If the email contains an account activation or magic link (e.g. Workday `https://.../activate/...`), navigate directly to that URL via `browser_navigate`. This activates the account and redirects straight into the application wizard.
      - If the email contains a numeric or alphanumeric code / OTP, type it into the verification input field.
      - If the email requires any other action or link confirmation, execute it directly.

### Pre-Declared MCP Tools (DO NOT RE-DISCOVER SCHEMA FILES):
NEVER call view_file, list_dir, or grep on ~/.gemini/antigravity-cli/mcp/ directories.
All tools are pre-declared and MUST be called directly:
- browser_navigate: call_mcp_tool(ServerName="playwright", ToolName="browser_navigate", Arguments={{"url": "<URL>"}})
- browser_snapshot: call_mcp_tool(ServerName="playwright", ToolName="browser_snapshot", Arguments={{}})
- browser_click: call_mcp_tool(ServerName="playwright", ToolName="browser_click", Arguments={{"target": "<SELECTOR_OR_REF>"}})
- browser_type: call_mcp_tool(ServerName="playwright", ToolName="browser_type", Arguments={{"target": "<SELECTOR_OR_REF>", "text": "<TEXT>"}})
- browser_fill_form: call_mcp_tool(ServerName="playwright", ToolName="browser_fill_form", Arguments={{"fields": [{{"name": "<LABEL>", "target": "<SELECTOR_OR_REF>", "type": "textbox", "value": "<TEXT>"}}]}})
- browser_select_option: call_mcp_tool(ServerName="playwright", ToolName="browser_select_option", Arguments={{"target": "<SELECTOR_OR_REF>", "values": ["<VALUE>"]}})
- browser_file_upload: call_mcp_tool(ServerName="playwright", ToolName="browser_file_upload", Arguments={{"paths": ["<PATH>"]}})
- browser_take_screenshot: call_mcp_tool(ServerName="playwright", ToolName="browser_take_screenshot", Arguments={{"path": "<PATH>", "fullPage": True}})
- browser_tabs: call_mcp_tool(ServerName="playwright", ToolName="browser_tabs", Arguments={{"action": "new"}})
- get_recent_emails: call_mcp_tool(ServerName="gmail-reader", ToolName="get_recent_emails", Arguments={{"seconds": 300}})

### ⚠️ ABSOLUTE CONSTRAINTS — READ CAREFULLY:
- **BROWSER-ONLY OPERATIONS**: You may ONLY use the Playwright MCP tools above for browser work. NEVER use `run_command` to check ports, list processes, kill processes (Stop-Process), query netstat/Get-NetTCPConnection, or inspect system state. The Chrome browser on CDP port 9222 is pre-started and the Playwright MCP server is connected — trust it completely.
- **NO SYSTEM DIAGNOSIS**: If a browser tool call fails, retry it once. Do not pivot to diagnosing or fixing infrastructure. If it fails twice, report the error and stop.
- **NO FILE SYSTEM SEARCHES**: Never run recursive directory searches. Use only explicitly provided file paths.

### High-Speed Safe Form Batching (Inspect-Batch-Verify):
To execute quickly without sacrificing accuracy:
1. **Single Inspection**: Snapshot the current section once using `browser_snapshot`.
2. **Batch Fill Static Inputs**: When multiple simple text or number fields are visible (First Name, Last Name, Phone Number, Address, Salary, Website URLs), execute filling sequentially or back-to-back in a single turn without pausing to re-snapshot between every simple scalar field.
3. **Interactive Controls**: Handle dynamic search comboboxes (Country, State, Source) and file choosers as necessary.
4. **Pre-Advance Verification**: Take ONE snapshot before clicking 'Save and Continue' or 'Submit' to confirm all required fields are satisfied and no validation error messages exist.
5. **Tenant Isolation Rule**: Company-specific tenant notes record observations from previous runs at this company, but never halt or fail if an optional or company-specific field (e.g. photo upload, relatives question) is not present on this specific job requisition.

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
1. **Tab Isolation**: Call `browser_tabs(action="new")` as the VERY FIRST tool call to open a fresh isolated tab. Then immediately navigate to the job URL.
2. **Navigate**: `browser_navigate` → `{job_url}`
3. If on a landing page, locate and click the "Apply" or "Apply Manually" button.
4. Discover input elements using `browser_snapshot` (returns the ARIA accessibility tree).
5. Fill all required fields matching the candidate profile keys using targeted `browser_fill_form` (avoid blind `browser_type` to guarantee inputs are populated without focus loss).
6. Upload the resume from `{profile.get("resume_file_path")}` using `browser_file_upload`.
7. Answer all screening / custom questions using the candidate's professional background and preferences.
8. Step through multi-page wizard steps if applicable.
{safety_instruction}
10. Capture a verification screenshot and save it directly to `{screenshot_path}`. Do NOT run recursive file searches across system directories.

### Output Requirement:
At the very end of your response, output:
## Execution Status: [READY_FOR_REVIEW | SUBMITTED | BLOCKED_MISSING_DATA | BLOCKED_JOB_CLOSED | BLOCKED_UI_ERROR | BLOCKED_CONFUSION]

## New Learnings
Summarize any specific form quirks, dynamic element behaviors, custom question formats, or portal changes you discovered during this run so they can be saved into permanent memory for future runs.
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
        """Runs an autonomous job application via the agy CLI and tracks state in SQLite."""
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
        profile_to_save = dict(profile)
        profile_to_save["_model"] = chosen_model
        self.db.create_task(
            task_id=task_id,
            job_url=job_url,
            portal_family=portal_family,
            mode=mode,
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

        # 6. Build prompt
        prompt = self.construct_agent_prompt(
            job_url=job_url,
            portal_family=portal_family,
            profile=profile,
            credentials=credentials,
            test_mode=test_mode,
            screenshot_path=screenshot_abs_path,
            error_screenshot_path=error_screenshot_abs_path
        )

        # 7. Invoke agy CLI with adaptive model and automatic fallback on decommissioning
        current_model = chosen_model
        proc = None
        stdout = ""
        stderr = ""

        try:
            while current_model:
                cmd = [
                    "agy",
                    "--model", current_model,
                    "--dangerously-skip-permissions",
                    "--output-format", "json",
                    f"--print-timeout={timeout_minutes}m"
                ]

                mode_label = "[TEST MODE]" if test_mode else "[REAL MODE]"
                print(f"\n{'=' * 60}\n[agy] {mode_label} Task {task_id} triggered for:\n{job_url}\nPortal Family: {portal_family} | Model: {current_model}\n{'=' * 60}")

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

                # Detect if model has been decommissioned / unrecognized by agy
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

            # Try to find and save conversation transcript
            agy_transcript = None
            try:
                agent_data = json.loads(stdout) if stdout else {}
            except json.JSONDecodeError:
                agent_data = {"response": stdout, "usage": {}}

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

            if proc.returncode != 0:
                logger.error("agy exited with code %d: %s", proc.returncode, stderr)
                usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
                self.db.update_task_progress(
                    task_id=task_id,
                    status="FAILED",
                    duration_seconds=duration,
                    usage=usage,
                    cost_usd=0,
                    summary=f"agy error (code {proc.returncode}): {stderr or 'Execution timed out or exited unexpectedly.'}"
                )
                return self.db.get_task_detail(task_id)

            response_text = agent_data.get("response", "")
            usage = agent_data.get("usage", {})

            # 8. Extract and persist 'New Learnings' into open-text memory
            learnings_match = re.search(r"## New Learnings\s*(.*)", response_text, re.DOTALL | re.IGNORECASE)
            if learnings_match:
                new_learnings = learnings_match.group(1).strip()
                if new_learnings:
                    self.memory_mgr.append_learnings(portal_family, new_learnings, company=domain)
                    print(f"\n[memory] Recorded new learnings for {portal_family} (tenant {domain}) into permanent memory.")

            # 9. Verify and register screenshot artifacts
            task_artifacts_dir = self.file_store.get_task_dir(task_id)
            screenshot_dest = Path(screenshot_abs_path)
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
            submitted_dest = task_artifacts_dir / "screenshot_submitted.png"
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
            error_dest = Path(error_screenshot_abs_path)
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

            # 10. Autonomous Status & Failure Mode Classification
            status_match = re.search(r"## Execution Status:\s*(\w+)", response_text, re.IGNORECASE)
            explicit_status = status_match.group(1).upper() if status_match else None

            if explicit_status and (explicit_status.startswith("BLOCKED_") or explicit_status in ["READY_FOR_REVIEW", "SUBMITTED", "INTERRUPTED"]):
                status = explicit_status
            elif test_mode:
                if has_screenshot:
                    status = "READY_FOR_REVIEW"
                elif has_error_screenshot or "interrupted" in response_text.lower() or "error" in response_text.lower():
                    status = "BLOCKED_UI_ERROR" if "error" in response_text.lower() else "INTERRUPTED"
                else:
                    status = "INCOMPLETE"
            else:
                status = "SUBMITTED" if ("submit" in response_text.lower() or "applied" in response_text.lower()) else "INCOMPLETE"

            # Record model performance metrics in dispatcher
            is_success = status in ["READY_FOR_REVIEW", "SUBMITTED"]
            dispatcher.record_result(current_model, is_success)

            # Update task record in persistent DB
            final_summary = f"[Model: {current_model}]\n{response_text}" if not response_text.startswith("[Model:") else response_text
            self.db.update_task_progress(
                task_id=task_id,
                status=status,
                duration_seconds=duration,
                usage=usage,
                cost_usd=0.0,
                summary=final_summary
            )

            # Log audit trail
            self.usage_tracker.log_application_run(
                job_url=job_url,
                portal_family=portal_family,
                status=status,
                duration_seconds=duration,
                usage=usage,
                model=current_model,
                mode=mode,
                summary=response_text,
                screenshot_path=screenshot_abs_path if has_screenshot else (error_screenshot_abs_path if has_error_screenshot else "")
            )

            usage_str = self.usage_tracker.format_usage_str(usage, current_model)
            print(f"\n[summary] Mode: {'TEST' if test_mode else 'REAL'} | Status: {status} | Duration: {duration:.1f}s | {usage_str}")
            return self.db.get_task_detail(task_id)

        except subprocess.TimeoutExpired:
            duration = time.time() - start_time
            self.db.update_task_progress(
                task_id=task_id,
                status="TIMEOUT",
                duration_seconds=duration,
                usage={"total_tokens": 0},
                cost_usd=0,
                summary="Execution timed out"
            )
            return self.db.get_task_detail(task_id)
        except Exception as e:
            duration = time.time() - start_time
            self.db.update_task_progress(
                task_id=task_id,
                status="ERROR",
                duration_seconds=duration,
                usage={"total_tokens": 0},
                cost_usd=0,
                summary=str(e)
            )
            return self.db.get_task_detail(task_id)
