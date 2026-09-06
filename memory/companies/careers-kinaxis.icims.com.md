# Icims Memory


### Discovered Nuances & Tips
- **iCIMS Portal Custom Dropdowns**: Standard `<select>` elements in iCIMS portals are often wrapped inside custom search-and-select widgets (`.dropdown-select` / custom combobox listboxes). When updating via automated DOM manipulation or Playwright actions, both setting `selectedIndex`/`value` and triggering `change` + `blur` events are necessary to clear field-level validation errors.
- **Nested iFrames**: iCIMS applications heavily use multi-level iFrames (`icims_content_iframe` and inner `icims_formFrame` for iForms). Target selection and JS execution must explicitly traverse these frame hierarchies.
The verification screenshot has been successfully saved to `D:\job_application_system\artifacts\task_1788675692600\screenshot_review.png`.

## Execution Status: READY_FOR_REVIEW

## New Learnings
- **iCIMS Portal Custom Dropdowns**: Standard `<select>` elements in iCIMS portals are often wrapped inside custom search-and-select widgets (`.dropdown-select` / custom combobox listboxes). When updating via automated DOM manipulation or Playwright actions, both setting `selectedIndex`/`value` and triggering `change` + `blur` events are necessary to clear field-level validation errors.
- **Nested iFrames**: iCIMS applications heavily use multi-level iFrames (`icims_content_iframe` and inner `icims_formFrame` for iForms). Target selection and JS execution must explicitly traverse these frame hierarchies.
