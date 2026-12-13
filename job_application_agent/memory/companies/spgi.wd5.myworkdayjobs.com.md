# S&P Global (Workday Tenant Memory)

## Company Specifics & Requirements
- **Tenant Domain**: `spgi.wd5.myworkdayjobs.com`
- **Mandatory Candidate Photo Verification**:
  - S&P Global requires an identity verification headshot (`Photo Upload*`) on Step 4 (Application Questions 2 of 2) for virtual interview identity matching.
  - Staging the photo within `artifacts/{task_id}/profile.jpg` ensures safe upload via `browser_file_upload`.
- **Relocation & Schedule**:
  - Supports `Hybrid` schedule preference.
  - Asks explicit question on whether personal relations or blood relatives are currently employed by S&P Global (defaults to `No`).
