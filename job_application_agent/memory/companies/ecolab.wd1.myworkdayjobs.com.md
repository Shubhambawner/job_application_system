# Workday Memory


### Discovered Nuances & Tips
- **Workday Create Account Wrapper Interception**: The `button[data-automation-id="createAccountSubmitButton"]` in this Workday instance is covered by an outer `div[data-automation-id="click_filter"]`. Direct clicks on the `<button>` element timed out due to pointer interception; targeting `div[aria-label="Create Account"][data-automation-id="click_filter"]` successfully triggered the submit.
- **Dynamic Field ID Selectors**: Text inputs across steps use composite IDs (e.g. `#name--legalName--firstName`, `#phoneNumber--phoneNumber`, `#primaryQuestionnaire--<hash>`). Targeting elements via exact CSS `#id` or substring attributes `input[id*="city"]` was significantly more reliable than standard ARIA labels when ARIA trees dynamically update upon dropdown selection.
- **Strict Option Matchers**: In Workday custom single-select listboxes, options like "No" match both "No" and "Not Sure". Matching using exact `li[data-value="..."]` or `ul[role="listbox"] li:has-text("No"):not(:has-text("Not"))` resolves strict mode violations.
