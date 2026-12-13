# Lever Portal Playbook

## Overview
Lever forms are clean, single-page application forms at `jobs.lever.co/<company>/<job_id>/apply`. No login required.

## Standard Field Mappings (Keys Only)
- Resume/CV -> `profile["resume_file_path"]` (Click "Attach Resume" or target `input[name="resume"]`)
- Full Name (`input[name="name"]`) -> `profile["full_name"]`
- Email (`input[name="email"]`) -> `profile["email"]`
- Phone (`input[name="phone"]`) -> `profile["phone"]`
- Current Company (`input[name="org"]`) -> `profile["current_employer"]`
- LinkedIn URL (`input[name="urls[LinkedIn]"]`) -> `profile["linkedin_url"]`
- GitHub URL (`input[name="urls[GitHub]"]`) -> `profile["github_url"]`
- Portfolio / Other (`input[name="urls[Portfolio]"]` or `Other website`) -> `profile["portfolio_url"]`

## Additional Questions
- Custom screening questions are rendered as text inputs, radio buttons, or checkboxes.
- Work authorization / sponsorship -> `profile["require_sponsorship"]` ("No").
- Notice period / availability -> `profile["notice_period"]` or `profile["earliest_start_date"]`.

## Safety Protocol
- Fill all fields.
- **STOP** at "Submit Application" button (`#btn-submit`). Do not click.
- Take screenshot.
