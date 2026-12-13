# Workday Portal Playbook (Universal ATS Engine)

## Overview
Workday is a multi-step wizard Applicant Tracking System (ATS). It typically requires account creation or login, followed by sequential sections: Contact Information, Experience & Education, Application Questions, Voluntary Disclosures, and Review.

## Authentication & Account Creation (Engine Level)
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

## UI Interaction Nuances (Universal Workday Mechanics)
- **Workday Honeypot Field**: The login form now embeds an invisible anti-automation honeypot input labeled `"Enter website. This input is for robots only, do not enter if you're human."`. Explicitly avoid populating inputs matching this pattern.
- **Custom Search Comboboxes**: Dropdown fields for Country, State, and Source are search inputs. Click the input, type the text (e.g. "India"), wait 500ms for the result list to appear, then click or press Enter on the matched option.
- **Hierarchical Sources**: When selecting source dropdowns (e.g. "How Did You Hear"), typing `"LinkedIn"` filters to `"LinkedIn Job Board"` or `"Contacted by Recruiter"`.
- **Notice Period Bracket Ranges**: Workday questionnaires typically format notice periods as discrete day brackets: `Less than 30 days`, `30 to 59 days`, `60 to 89 days`, or `90 or more days`. Map candidate months (e.g. 2 months) to the corresponding day bracket (`60 to 89 days`).
- **Date Inputs (Spinbuttons)**: Workday experience dates use composite `spinbutton` controls for Month and Year instead of standard textboxes. Populate using targeted ref typing or dispatching change DOM events.
- **Checkbox State Toggling**: On Terms & Conditions checkboxes (`Yes, I acknowledge that I have read...`), clicking the parent `<label>` element reliably toggles `[checked]`, whereas targeting the inner checkbox directly may only focus the control.
- **Resume Upload Dropzone**: The upload dropzone accepts PDF: use `profile["resume_file_path"]`.
- **Navigation Buttons**: Advance by clicking "Save and Continue". Do NOT click "Save for Later".

## Safety Protocol
- On the final **"Review"** step in Test Mode: **STOP**. Do NOT click the "Submit" button. Take a screenshot of the review screen and confirm completion readiness.
- In Real Mode: Proceed to submit only when explicitly commanded.
