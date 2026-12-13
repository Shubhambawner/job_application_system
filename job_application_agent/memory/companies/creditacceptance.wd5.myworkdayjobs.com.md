# Credit Acceptance (Workday Tenant Memory)

## Company Specifics & Requirements
- **Tenant Domain**: `creditacceptance.wd5.myworkdayjobs.com`
- **Human Bot-Filter Question**:
  - Credit Acceptance incorporates an anti-bot screening question within Application Questions: *"We like to keep things human here. To help us filter out bots, please tell us: What is two plus two?"* with option choices `2`, `1972`, `6`, `4`, `18`. Map to `4`.


### Discovered Nuances & Tips
1. **Post-Login Routing in Workday**: When logging in via the email modal on Workday (`applyManually`), a direct SPA state mismatch can occasionally show a transient error (`Something went wrong - VPS error`). Navigating directly or re-triggering the URL `/apply/applyManually` immediately recovers the authenticated session and correctly lands on Step 1 ("My Information").
2. **Account Profile Pre-fill**: Stored candidate profiles on Workday retain existing contact details, education, resume, and experience entries. Verifying these pre-filled values against candidate facts ensures rapid step-through without re-entering unchanged data.
3. **Credit Acceptance Screening Bot Check**: The question *"We like to keep things human here. To help us filter out bots, please tell us: What is two plus two?"* is accurately resolved to option `4`.
4. **EoR Screening Pattern**: Credit Acceptance utilizes explicit two-part Employer of Record (EoR) agreement questions for remote Indian candidates, both of which require affirmative confirmation ("Yes" and "I understand this is not a direct employment role with Credit Acceptance").
