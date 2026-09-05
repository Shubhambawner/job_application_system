# Ashby Portal Playbook

## Overview
Ashby is a fast, single-page React-based ATS. It generally displays the job description followed by an embedded application form or a modal. No login or password is required.

## Standard Field Mappings (Keys Only)
- Full Name -> `profile["full_name"]` (or split into First Name -> `profile["first_name"]`, Last Name -> `profile["last_name"]`)
- Email -> `profile["email"]`
- Phone -> `profile["phone"]`
- Resume -> `profile["resume_file_path"]` (standard file input or file dropzone)
- LinkedIn URL -> `profile["linkedin_url"]`
- GitHub URL -> `profile["github_url"]`
- Portfolio / Website -> `profile["portfolio_url"]`
- Current Company / Employer -> `profile["current_employer"]`
- Location / City -> `profile["city"]`

## Custom Questions & Common Formats
- "Are you authorized to work in [Country]?" -> `profile["work_authorization"]`
- "Will you now or in the future require visa sponsorship?" -> `profile["require_sponsorship"]`
- "Notice period" -> `profile["notice_period"]`
- "Years of experience" -> `profile["years_of_experience"]`
- Voluntary Self-Identification / EEO:
  - Gender -> `profile["eeo_gender"]`
  - Race / Ethnicity -> `profile["eeo_race_ethnicity"]`
  - Veteran Status -> `profile["eeo_veteran_status"]`
  - Disability Status -> `profile["eeo_disability_status"]`

## UI Interaction Nuances
- Form inputs update reactively; trigger change/input events if filling programmatically.
- Uploading resume often auto-parses name and email—verify that existing values are not overwritten by parsing errors.
- Ensure all mandatory asterisks (*) are satisfied before stopping.

## Safety Protocol
- Scroll down to review all filled fields.
- **STOP** before clicking "Submit Application".
- Capture a screenshot of the filled form.


### Discovered Nuances & Tips
- **Ashby Minimalist Form Structure**: This Ashby requisition for Kantiv uses a single-section application layout requiring only three core fields: `_systemfield_name`, `_systemfield_email`, and `_systemfield_resume`. No secondary screening questions, EEO questionnaires, or work authorization dropdowns were rendered.
- **Resume Upload Target**: The form includes two file input elements in the DOM:
  1. An optional top banner input for "Autofill from resume" (unnamed `input[type=file]`).
  2. The actual application attachment input `#_systemfield_resume` (`input[type=file]`). Target `#_systemfield_resume` directly using Playwright's `setInputFiles` to upload the candidate's CV cleanly without unintentionally triggering autofill overwrites on pre-entered fields.
- **Viewport Dimension Impact on Ashby Sticky UI**: When capturing full-page screenshots on Ashby with small default viewports (e.g. height < 500px), the sticky company header banner and tab bar can overlap form inputs in full-page renders. Resizing the viewport to standard desktop dimensions (1280x900) prevents header overlap and produces clean visual verification artifacts.


### Discovered Nuances & Tips
- **Ashby Minimalist Single-Section Schema**: Certain Ashby job postings (such as Kantiv's technical engineering roles) forego the traditional multi-step flow, custom screening questionnaires, and EEO voluntary disclosures in favor of a 3-field minimalist layout (`_systemfield_name`, `_systemfield_email`, and `_systemfield_resume`).
- **File Input Differentiation**: The top banner contains an autofill file input (`input[type=file]` without an id) intended to trigger OCR/parsing, while the actual application attachment input is uniquely identified as `#_systemfield_resume`. Attaching directly to `#_systemfield_resume` ensures the resume is uploaded without triggering unpredictable autofill race conditions on text fields.
- **Form State Reactivity**: Populating `_systemfield_name` and `_systemfield_email` via standard Playwright fill triggers all necessary React synthetic input and change events, properly validating the form without requiring manual blur or synthetic keypress dispatching.


### Discovered Nuances & Tips
- **Direct File Input Targeting on Ashby Forms**: When uploading a resume without triggering unintentional autofill behavior, targeting the specific attachment input (`#_systemfield_resume`) using Playwright's `setInputFiles` prevents any OCR overwrite of pre-filled candidate inputs, while bypassing the optional top-banner "Autofill from resume" file chooser.
- **Fast React State Commitment**: On Ashby's minimalist layout, populating `_systemfield_name` and `_systemfield_email` via standard Playwright input triggers React state updates immediately without requiring synthetic blur or change events.
- **Standard Viewport Stability**: Maintaining a `1280x900` viewport ensures the entire single-section form—from the top banner down to the unclicked `Submit Application` button—is visible in a single viewport frame without element truncation or sticky header overlap.
