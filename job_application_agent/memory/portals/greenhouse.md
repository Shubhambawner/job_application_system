# Greenhouse Portal Playbook

## Overview
Greenhouse is a standard, declarative single-page ATS form (or embedded iframe). No user login or registration is required.

## Standard Field Mappings (Keys Only)
- First Name (`#first_name`) -> `profile["first_name"]`
- Last Name (`#last_name`) -> `profile["last_name"]`
- Email (`#email`) -> `profile["email"]`
- Phone (`#phone`) -> `profile["phone"]`
- Resume / CV -> `profile["resume_file_path"]` (Click "Attach" button or fill `#resume_file`)
- LinkedIn Profile -> `profile["linkedin_url"]`
- Website / GitHub -> `profile["github_url"]` or `profile["portfolio_url"]`

## Custom Questions & Dropdowns
- Greenhouse custom fields frequently use `<select>` elements or Chosen.js searchable dropdowns.
- Work authorization & sponsorship questions -> `profile["require_sponsorship"]` ("No") and `profile["work_authorization"]`.
- Gender, Veteran, and Disability fields match `profile["eeo_*"]` values.
- Consent to data processing / Privacy checkbox -> Check / "Yes" (`profile["consent_data_processing"]`).

## UI Interaction Nuances
- Sometimes rendered inside an `<iframe>` (check for `iframe#grnhse_iframe`).
- File uploads: The file input is often `input[type="file"][name="job_application[answers_attributes][...][attachment]"]` or hidden beneath an "Attach" button.

## Safety Protocol
- Verify all required fields have values.
- **STOP** at "Submit Application" button (`#submit_app`). Do not click.
- Take a verification screenshot.
