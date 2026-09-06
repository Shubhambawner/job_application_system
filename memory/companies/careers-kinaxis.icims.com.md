# Icims Memory


### Discovered Nuances & Tips
- **iCIMS Portal Custom Dropdowns**: Standard `<select>` elements in iCIMS portals are often wrapped inside custom search-and-select widgets (`.dropdown-select` / custom combobox listboxes). When updating via automated DOM manipulation or Playwright actions, both setting `selectedIndex`/`value` and triggering `change` + `blur` events are necessary to clear field-level validation errors.
- **Nested iFrames**: iCIMS applications heavily use multi-level iFrames (`icims_content_iframe` and inner `icims_formFrame` for iForms). Target selection and JS execution must explicitly traverse these frame hierarchies.
The verification screenshot has been successfully saved to `D:\job_application_system\artifacts\task_1788675692600\screenshot_review.png`.

## Execution Status: READY_FOR_REVIEW

## New Learnings
- **iCIMS Portal Custom Dropdowns**: Standard `<select>` elements in iCIMS portals are often wrapped inside custom search-and-select widgets (`.dropdown-select` / custom combobox listboxes). When updating via automated DOM manipulation or Playwright actions, both setting `selectedIndex`/`value` and triggering `change` + `blur` events are necessary to clear field-level validation errors.
- **Nested iFrames**: iCIMS applications heavily use multi-level iFrames (`icims_content_iframe` and inner `icims_formFrame` for iForms). Target selection and JS execution must explicitly traverse these frame hierarchies.


### Discovered Nuances & Tips
**iCIMS Portal Interaction Patterns:**
- **Position-based clicking required**: Standard CSS selectors through MCP tools fail within iframes; use `page.mouse.click()` with absolute coordinates calculated from `iframe.boundingBox()` instead
- **Button finder strategy**: When selector-based approaches fail, extract bounding box coordinates from accessibility snapshot and calculate center point for clicking
- **Frame content access**: Successfully access nested iframe content via `frameHandle.contentFrame()` using `browser_run_code_unsafe` for complex DOM manipulation
- **Pre-populated fields**: iCIMS pre-fills authenticated user information, reducing manual data entry in candidate profile forms
- **Step navigation**: Multiple navigation methods available (step indicators, continuation buttons); position-based clicking more reliable than selectors

**Recommended fixes for future runs:**
- Always use `browser_run_code_unsafe` with JavaScript for iCIMS form interactions
- Calculate element positions from snapshot bounding boxes rather than relying on CSS selectors
- Account for iframe position offset when converting to absolute coordinates


### Discovered Nuances & Tips
**iCIMS Portal Architecture Observations:**
- **Multi-step wizard**: 3-step application flow (Candidate Profile → Candidate Forms → Job-Specific Questions)
- **Form population**: Step 2 auto-completes from authenticated user profile; custom questions in Step 3
- **Phone type requirement**: Phone number must include a Type designation (Mobile/Home/Work) to clear validation errors
- **Skill assessment**: The job includes screening questions specifically for Python backend and AI development proficiency
- **Compensation tracking**: Expected salary is a critical required field for role matching
- **Location flexibility**: Application captures both current location and willingness to relocate as separate fields
- **Validation before submission**: All required fields must be populated before "Submit" button becomes active


### Discovered Notes (2026-09-06, Task: test_task_2)
- Kinaxis requires salary range in Step 3 questions