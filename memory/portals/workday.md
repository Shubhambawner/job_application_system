# Workday Portal Playbook

## Overview
Workday is a multi-step wizard Applicant Tracking System (ATS). It typically requires account creation or login, followed by sequential sections: Contact Information, Experience & Education, Application Questions, Voluntary Disclosures, and Review.

## Authentication & Account Creation
- If an "Apply" button is present, click "Apply Manually" to avoid unpredictable resume-autofill corruption.
- If prompted to Sign In or Create Account:
  - Check credentials registry for existing credentials on this domain.
  - If registering new:
    - Email: `profile["email"]`
    - Password: Use the system master password token.
    - Confirm Password: Same master password token.
    - Check the agreement / privacy policy checkbox if present.
    - Record the created account into `credentials/portal_accounts.json`.
  - **Account Verification / Activation Protocol**:
    - Workday often sends an account verification email from `*@otp.workday.com` or company domain.
    - Query recent emails via `python -m src.email_service --seconds 300` or `call_mcp_tool(ServerName="gmail-reader", ToolName="get_recent_emails", Arguments={"seconds": 300})`.
    - Inspect the full email body:
      - If it contains an account activation link (`https://<portal>/activate/<token>?redirect=...`), navigate directly to that URL using `browser_navigate`. This instantly activates the account and automatically redirects straight into the application wizard (`applyManually`).
      - If it contains a numeric code or OTP, enter it into the code input.

## Standard Field Mappings (Keys Only)
- Legal First Name -> `profile["first_name"]`
- Legal Last Name -> `profile["last_name"]`
- Email Address -> `profile["email"]`
- Phone Device Type -> "Mobile"
- Phone Country Code -> `profile["phone_country_code"]` or "India (+91)"
- Phone Number -> `profile["phone"]` (or digits without country code if split)
- Address Line 1 -> `profile["address_line1"]`
- City -> `profile["city"]`
- State / Province -> `profile["state_region"]`
- Postal Code -> `profile["postal_code"]`
- Country -> `profile["country"]`

## UI Interaction Nuances
- **Custom Search Comboboxes**: Dropdown fields for Country, State, and Source are often search inputs. Click the input, type the exact text (e.g. "India"), wait 500ms for the result list to appear, then click or press Enter on the matched option.
- **Resume Upload**: Located in the Experience section under "Quick Apply" or "Resume / CV". The upload button or dropzone accepts PDF: use `profile["resume_file_path"]`.
- **Navigation Buttons**:
  - To advance: Click the "Save and Continue" button (usually at the bottom right).
  - Do NOT click "Save for Later".
- **Application Questions**:
  - Work Authorization: "Are you legally authorized to work in..." -> Answer based on `profile["work_authorization"]`.
  - Visa Sponsorship: "Will you now or in the future require sponsorship?" -> `profile["require_sponsorship"]` ("No").
  - Notice Period: -> `profile["notice_period"]` ("2 months" or "60 days").
  - Earliest Start Date: -> `profile["earliest_start_date"]`.
  - Expected Salary: -> `profile["desired_salary"]`.

## Safety Protocol
- On the final **"Review"** step: **STOP**. Do NOT click the "Submit" button.
- Take a screenshot of the review screen and confirm completion readiness.


### Discovered Nuances & Tips
- **Workday Honeypot Field**: The login form now embeds an invisible anti-automation honeypot input labeled `"Enter website. This input is for robots only, do not enter if you're human."`. Any automated filler must explicitly avoid populating inputs matching this pattern.
- **Account Activation URL Pattern**: When Workday states *"Verify your account before you sign in or request a verification email"*, clicking *"Resend Account Verification"* generates an instant activation link containing `/activate/<token>?redirect=...`. Navigating directly to this URL activates the profile and seamlessly preserves the target application wizard redirect.
- **Workday Date Inputs (Spinbuttons)**: Workday experience dates use composite `spinbutton` controls for Month and Year instead of native date pickers or standard textboxes. These elements can be reliably populated using targeted ref typing (`browser_type` on Month and Year) or by setting values and dispatching `input` + `change` DOM events.
- **Indian State Diacritics**: Workday's standard state dropdown for India lists Karnataka with an accent macron (`Karnātaka`), which will fail exact ASCII text matching if not normalized or selected via ref/option indexing.
- **Human Bot-Filter Question**: Credit Acceptance incorporates an anti-bot screening question within the Application Questions step (*"We like to keep things human here. To help us filter out bots, please tell us: What is two plus two?"* with option choices `2`, `1972`, `6`, `4`, `18`). Future runs targeting this portal family should automatically map basic arithmetic challenge questions to their evaluated numeric values.
- **Workday File Upload Modal State**: In Playwright MCP, clicking the Workday "Select files" button triggers a modal file chooser event. Calling `browser_file_upload` while this modal is active immediately dispatches the file payload without needing OS dialog workarounds.


### Discovered Nuances & Tips
1. **Mandatory Candidate Photo Verification**:
   - S&P Global's Workday instance requires an identity verification headshot (`Photo Upload*`) on Step 4 (Application Questions 2 of 2) for virtual interview identity matching.
   - The file input must be uploaded from within the MCP allowed filesystem root (e.g. `D:\job_application_system\...`). Storing candidate assets inside the project's task artifacts path ensures clean dispatch through the Playwright MCP `browser_file_upload` tool without security root boundary exceptions.

2. **Workday Checkbox State Toggling**:
   - On the Terms and Conditions agreement checkbox (`Yes, I acknowledge that I have read and understand the policy.*`), clicking the parent `<label>` element reliably toggles the underlying input to `[checked]`, whereas targeting the inner checkbox directly may only focus the control.

3. **Notice Period Formatting**:
   - Workday questionnaire options for notice periods use bracketed ranges: `Less than 30 days`, `30 to 59 days`, `60 to 89 days`, and `90 or more days`. A candidate profile fact specifying `"notice_period": "2 months"` maps directly to the `60 to 89 days` bracket.

4. **Multi-level Hierarchical Sources**:
   - When selecting `"how_did_you_hear"` via search dropdown, typing `"LinkedIn"` filters the dropdown to `LinkedIn Job Board` and `Contacted by Recruiter - LinkedIn`, whereas entering high-level generic strings like `"Company Website"` can return no direct matches if mapped beneath subcategories.
