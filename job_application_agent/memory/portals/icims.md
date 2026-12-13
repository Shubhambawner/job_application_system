# iCIMS Portal Architecture & Automation Patterns

This file documents universal architectural rules, DOM conventions, and interaction patterns for iCIMS Applicant Tracking System (`*.icims.com`).

---

## 1. Multi-Level Frame Hierarchy (Zero Collision / Frame Isolation)
- **Root Content Iframe**: iCIMS wraps almost all application wizards and forms in a top-level iframe named `icims_content_iframe`:
  ```js
  const contentFrame = page.locator('iframe[name="icims_content_iframe"]').contentFrame();
  ```
- **Nested iForms Iframe**: Candidate forms and demographic questionnaires (Step 2) are typically loaded in a secondary nested iframe inside `icims_content_iframe`:
  ```js
  const formFrame = page.locator('iframe[name="icims_content_iframe"]').contentFrame()
                        .locator('iframe[name="icims_formFrame"]').contentFrame();
  ```
- When using Playwright selectors directly, target frames explicitly via `iframe[name="icims_content_iframe"] >> locator`.

---

## 2. GDPR Intake & Account Creation
- **Initial Gate**: Unauthenticated applicants start on an initial GDPR consent / email entry screen:
  - Email input: `input[type="email"]` -> `profile.email`
  - Consent checkbox: `input[type="checkbox"]` -> `profile.consent_data_processing`
  - Submission: `button:has-text("Next")`
- **Login Credentials**:
  - Email/Login: `profile.email`
  - Password fields: Requires minimum 8 characters with upper, lower, numeric, and special character. Set both `Password` and `Password (Re-enter)` to `credentials.master_password_token`.

---

## 3. Resume Upload Handling
- **File Input Visibility**: The underlying `<input type="file" name="PortalProfileFields.Resume_File">` is often hidden behind custom UI buttons (`.iCIMS_resumeUpload`, `button:has-text("My Computer")`).
- **Unhiding & Upload**:
  - If standard file chooser listener times out, unhide the input element via JS:
    ```js
    const input = doc.querySelector('input[type="file"][name="PortalProfileFields.Resume_File"]');
    if (input) { input.style.display = 'block'; input.style.visibility = 'visible'; }
    ```
  - Or trigger click on `.iCIMS_resumeUpload` while listening for `page.waitForEvent('filechooser')`.
- **Parsing Waiter**: Once uploaded, wait for `Parsing resume, please wait...` to disappear before modifying fields.

---

## 4. Custom Combobox & Dropdown Quirks
- **Phone Type (`-1_PersonProfileFields.PhoneType`)**:
  - The phone type `<select>` often has options: `""`, `"Mobile"`, `"Home"`, `"Work"`.
  - Setting `select.selectedIndex = 1` and dispatching both `change` and `blur` events is required to clear `"Phones (1) - Type: required"`.
- **Country / State Autocomplete**:
  - iCIMS uses search-filtered listboxes for Country and State/Province.
  - Click the combobox to open the listbox, type the search string (e.g. `profile.country`, `profile.state_region`), snapshot the listbox options, and click the matching `option`.

---

## 5. Candidate Profile Schema Key Mapping
| Form Field Label | Schema Key | Fallback / Default |
| :--- | :--- | :--- |
| First Name | `profile.first_name` | - |
| Last Name | `profile.last_name` | - |
| Email / Login | `profile.email` | - |
| Phone Number | `profile.phone_number_without_code` | `profile.phone` |
| Phone Type | `Mobile` | First option |
| SMS Consent | `profile.consent_sms_updates` | `Yes` |
| Address Line 1 | `profile.address_line1` | - |
| City | `profile.city` | - |
| Country | `profile.country` | `India` |
| State/Province | `profile.state_region` | `Karnataka` |
| Desired Salary / Compensation | `profile.desired_salary` | `30 LPA INR` |
| Notice Period | `profile.notice_period` | `2 months` |
| Work Authorization | `profile.require_sponsorship` (`No` -> Eligible) | Eligible without sponsorship |
| AI Consent | `profile.consent_data_processing` | `Yes` |
