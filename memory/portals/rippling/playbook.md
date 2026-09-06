# Rippling ATS Portal Playbook

## Overview
Rippling ATS (`ats.rippling.com`) displays a job description with an "Apply" button that opens a modern multi-field application form.

## Standard Field Mappings (Keys Only)
- First Name -> `profile["first_name"]`
- Last Name -> `profile["last_name"]`
- Email -> `profile["email"]`
- Phone -> `profile["phone"]`
- Resume -> `profile["resume_file_path"]` (upload input)
- LinkedIn Profile -> `profile["linkedin_url"]`
- Location / Address -> `profile["city"]`, `profile["country"]`

## Custom Questions & Dropdowns
- Work authorization / sponsorship -> `profile["require_sponsorship"]` ("No") and `profile["work_authorization"]`.
- Notice period / availability -> `profile["notice_period"]`.
- Desired salary / compensation -> `profile["desired_salary"]`.

## UI Interaction Nuances
- Form validation is active on blur or input.
- File upload parses resume and may trigger temporary loading indicators. Wait for upload completion before proceeding.

## Safety Protocol
- Fill all fields.
- **STOP** before clicking "Submit Application".
- Take screenshot.


### Discovered Nuances & Tips
1. **Resume-First Auto-Fill Workflow**:
   - In Rippling ATS (`ats.rippling.com`), uploading the resume to the first file input triggers an automatic parsing service (`/parse_resume`) that populates `First name`, `Last name`, `Email`, `Current company`, `Phone`, `Location`, and `LinkedIn Link`.
   - **Important**: The resume parser may extract an older or alternate email address found within the resume text (`user@example.com`). The agent must explicitly overwrite the email field with the authoritative candidate profile email (`shubhambawner.ai@gmail.com`).

2. **Single-Page Application Structure vs. Wizard**:
   - While the URL contains `step=application`, jobs without custom screening questionnaires or EEOC surveys consolidate all inputs into a single page.
   - For these postings, the button labeled **"Apply"** at the bottom of `step=application` submits the application directly via `POST /candidates`. There is no separate multi-page review step, making it critical to halt immediately once all fields are validated on this view.

3. **Cloudflare Turnstile Pre-Submission Trigger**:
   - Rippling integrates Cloudflare Turnstile (`challenges.cloudflare.com/turnstile/v0/api.js`). When "Apply" is triggered, Turnstile generates a token attached as `cf-turnstile-response` to the payload. Ensure Turnstile containers are not obstructed if automated submission is required.

4. **File Input Selector Nuance**:
   - File inputs are hidden standard inputs with `accept=".doc,.docx,.pdf"`. Setting files directly on `page.locator('input[type="file"]').first()` reliably attaches the resume and triggers the parsing callback without needing to trigger native OS file-picker modal state.
