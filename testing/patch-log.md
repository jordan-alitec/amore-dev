# Patch Log

## What changed
- Refined `system-testing.md` to reflect the current automated coverage in `am_unit_test`.
- Added a coverage matrix showing which scenarios are fully handled, partially handled, and still pending.
- Renumbered the downstream checklist sections to keep the document consistent.

## Why
- The original test plan listed desired scenarios, but the repository now has an actual `am_unit_test` suite that should be reflected in the plan.
- The document needs to distinguish between implemented scenario coverage and future work.

## Files touched
- `system-testing.md`

## Verification
- Cross-checked the coverage list against the current test files under `custom/am_unit_test/tests`.
- Confirmed the renamed sections still render in order and the coverage section is present.

## Remaining risks
- The plan still includes scenario items that are not yet automated.
- Some “partially handled” items need dedicated `HttpCase` or end-to-end browser coverage later.
