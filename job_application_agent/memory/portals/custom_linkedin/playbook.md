# Technical Guide: Custom LinkedIn & Embedded ATS Automations

## Authentication & Access Flow
* **LinkedIn Public Job Postings / Modal Gate**:
  * Unauthenticated sessions clicking `button[data-modal="job-details-topcard-apply-modal"]` trigger an authentication modal rather than exposing the external ATS apply URL directly.
  * **Handling**: Ensure the browser context holds an active, authenticated LinkedIn session before interacting with apply triggers on `linkedin.com/jobs`, or parse the underlying redirect link directly from application metadata prior to modal invocation.

## Frame Hierarchy & Traversal
* **Context Structure**: Standard top-level navigation occurs when redirecting from LinkedIn topcard modals to vendor ATS endpoints (e.g., Phenom People / Adobe / Cisco ATS).
* **Traversal Strategy**: If embedded within iframe wrappers, ensure execution target context is updated to match the active form container frame before attempting file input modal triggers or element selection.

## Form Structure & Multi-Page Wizards
* **Phenom People Multi-Step Forms**:
  * Step progression (e.g., clicking `Next` or `Submit`) requires pre-advance validation of all required fields on the active panel.
  * **Pre-Advance Verification**: Submit actions fail silently or show field validation errors if custom inputs and checkboxes do not emit required lifecycle DOM events prior to clicking navigation triggers.

## Field-Specific Quirks & Tested Call Patterns

### 1. File Upload Handling
* **Trigger Mechanism**: Clicking the upload UI trigger is required to bind Playwright's `fileChooser` listener before calling upload actions.
  * **Phenom / Adobe ATS**: Click `Upload Resume` button.
  * **Phenom / Cisco ATS**: Click `Upload from PC` button.
* **Execution Pattern**:
  ```js
  // Trigger file chooser listener prior to payload transmission
  await page.click('button:has-text("Upload Resume"), button:has-text("Upload from PC")');
  // Pass file payload to Playwright fileChooser listener
  ```

### 2. Custom Dropdowns & Phenom Select Mapping
* **Internal Value Mapping**: Phenom People dropdowns (`select`) map visible option text to synthetic internal key identifiers (e.g., `QUESTION_MULTIPLE_CHOICE_ANSWER-...`).
* **Handling Strategy**:
  * Set option values using exact internal keys via option `.value` or select directly by option element index/text.
  * Direct JS setting example for dynamic elements (`deviceType`, `cntryFields.region`, `educationData[0].degree`):
  ```js
  const select = document.querySelector('select[name="cntryFields.region"]');
  select.value = "INTERNAL_OPTION_KEY";
  select.dispatchEvent(new Event('change', { bubbles: true }));
  select.dispatchEvent(new Event('blur', { bubbles: true }));
  ```

### 3. Text Inputs with Validation Bindings (e.g., City Input)
* **JS Event Dispatching**: Custom text inputs bound to validation frameworks do not register value changes solely via standard keyboard typing or property assignment.
* **Required Event Pipeline**: `input` -> `change` -> `blur`.
  ```js
  const input = document.querySelector('#cityInput');
  input.value = 'San Jose';
  input.dispatchEvent(new Event('input', { bubbles: true }));
  input.dispatchEvent(new Event('change', { bubbles: true }));
  input.dispatchEvent(new Event('blur', { bubbles: true }));
  ```

### 4. Required Consent Checkboxes
* Consent checkboxes enforce state validation through explicit DOM change handlers.
* **Execution Pattern**:
  ```js
  const checkbox = document.querySelector('input[type="checkbox"][required]');
  checkbox.checked = true;
  checkbox.dispatchEvent(new Event('change', { bubbles: true }));
  checkbox.dispatchEvent(new Event('blur', { bubbles: true }));
  ```

## Known Traps & What to Avoid
* **Unauthenticated LinkedIn Topcard Clicks**: Never click topcard apply buttons in guest sessions; it leads to authentication deadlocks instead of exposing the external application form.
* **Direct File Path Insertion**: Avoid setting `input[type="file"]` value properties directly without triggering the interactive `Upload Resume` / `Upload from PC` element to attach the active `fileChooser`.
* **Silent Validation Failures**: Never click `Next` or `Submit` immediately after mutating dropdowns or inputs without explicitly emitting `change` and `blur` events.