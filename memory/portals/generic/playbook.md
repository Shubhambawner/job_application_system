# Generic / Custom ATS Portal Playbook

## Overview
Fallback playbook for direct company career pages or unclassified applicant tracking systems.

## General Strategy
1. **Find the Apply Button**: Locate and click "Apply", "Apply for this job", "Apply Now", or "Start Application".
2. **Account Requirement**:
   - If an account is required (Sign In / Register), check `credentials/portal_accounts.json`.
   - If registering, use `profile["email"]` and the system master password token. If an OTP is sent, retrieve via Gmail MCP.
   - Record created credentials.
3. **Field Identification by Semantic Matching**:
   - First Name / Given Name -> `profile["first_name"]`
   - Last Name / Family Name / Surname -> `profile["last_name"]`
   - Full Name -> `profile["full_name"]`
   - Email -> `profile["email"]`
   - Phone / Mobile -> `profile["phone"]`
   - Resume / CV -> `profile["resume_file_path"]`
   - Cover Letter -> `profile["cover_letter_file_path"]` (if required)
   - LinkedIn -> `profile["linkedin_url"]`
   - GitHub -> `profile["github_url"]`
   - Portfolio / Website -> `profile["portfolio_url"]`
   - Address -> `profile["address_line1"]`, `profile["city"]`, `profile["country"]`
   - Current Title -> `profile["current_title"]`
   - Current Employer -> `profile["current_employer"]`
   - Years of Experience -> `profile["years_of_experience"]`
   - Notice Period -> `profile["notice_period"]`
   - Work Authorization -> `profile["work_authorization"]`
   - Sponsorship Needed -> `profile["require_sponsorship"]` ("No")

## Safety Protocol
- Fill all required fields.
- Advance through wizard steps if multi-page.
- On final review or submit page: **STOP**. Do NOT click "Submit Application".
- Take a screenshot and report status.
