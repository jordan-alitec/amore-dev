# Static Prototype Monitor Design

## Goal

Make the Odoo front-desk monitor visually conform to the supplied `amore_kiosk_monitor_static` prototype without weakening the existing monitor security, live synchronization, or staff actions.

## Visual contract

- The prototype is authoritative for the 1536×1024 desktop composition: header tools, three primary panels, compact alert rows, four-card queue, and footer.
- Reuse the monitor's real check-in projection. Do not invent membership IDs, package expiry, visit counts, invoice totals, or staff actions when the secured projection does not supply them.
- Reuse the prototype's inline SVG sprite geometry so icon shape, stroke weight, and spacing match exactly; add no frontend dependency.
- Keep monitor navigation, invoice detail links, alert acknowledgement, queue-history modal, and versioned Allow Gym action behavior unchanged.
- Display the Allow Gym call to action only as enabled when `can_allow_gym` is true. An R1 check-in that lacks staff permission or package eligibility may show an explanatory disabled control.

## Layout and responsive behavior

- Hide backend navigation and the environment ribbon only while the dashboard action is active.
- At desktop width, keep a primary two-panel track (latest check-in + current alerts/actions) beside the summary/alert sidebar. The queue belongs below only the primary track, matching the prototype.
- Preserve the desktop composition on an iPad Air in landscape at 1180×820. Scale the complete 1536px prototype canvas proportionally to about 67%, center it horizontally, and constrain the monitor action to one viewport so the header, main cards, queue, and footer are visible without scrolling.
- Apply the scaled-canvas treatment only when both the viewport width and height identify the iPad-sized landscape surface. Larger desktop viewports retain the unscaled prototype geometry; narrow portrait/mobile widths retain the existing stacked fallback.
- Do not independently compress columns or font sizes at the iPad breakpoint. A single proportional scale keeps spacing, typography hierarchy, hit-target relationships, and card proportions consistent with the approved prototype.
- The sidebar alert work queue remains scrollable and bounded. Each unresolved alert is a compact row with its existing acknowledgement and financial-detail controls preserved.
- Remove the explanatory Allow Gym eligibility hint below the action button. Capability gating, disabled state, and the server-authoritative action remain unchanged.
- Rename the queue heading from `24-hour Check-In Queue` to `Check-In History`.
- Move the check-in history section below the complete primary/sidebar dashboard grid so it spans the full dashboard width. Render the six most recent records in a single row, keeping the existing section height so the iPad Air landscape layout still fits inside 1180×820.
- Expand `.o_monitor_member_card` across the former member/action columns. Keep the member image on the left; place the secured member/check-in detail grid and compact `Front Desk Actions` block beside each other in the card's right-hand area.
- Remove the separate current-alert/action panel entirely. Render every unresolved latest-check-in alert once as a heading-free, full-width band below the member details/actions, matching the supplied reference. Preserve the permission-gated outstanding-invoice detail action for authorized staff and bound unusually long alert sets with internal scrolling.
- Continue showing only fields supplied by the secured monitor projection. Do not invent the reference's sample member ID, last check-in, package expiry, visit count, or invoice total when those values are unavailable.
- Align the embedded `Front Desk Actions` block with the member-name row. Keep identity and actions in the first row, then place `.o_kiosk_monitor_meta_grid` in a full-width two-column row beneath both tracks with increased row and column spacing.
- Remove `Check-In Type` from the latest-member metadata and replace it with `Next Package Expiry`. Supply the value through the secured monitor projection as the earliest eligible active/upcoming fitness package's effective expiry date, preferring `extended_date` over `expiry_date`; render a neutral fallback when none exists.
- Pack the latest-check-in alert bands directly after the member details instead of stretching them to the bottom of the card. Preserve the card's overall height and leave any unused whitespace below the alerts.
- Enlarge the top-right status ribbon and use a heavier label while preserving the existing status colors and clipped-corner shape.
- Increase the latest-check-in alert title and description typography. Render the sidebar `Member Alerts` panel only when a check-in from the latest fixed 24 hours contains at least one unresolved alert; acknowledged alerts disappear immediately, alerts age out automatically after exactly 24 hours, and the empty-state panel is omitted. This summary cutoff is independent of the configurable history/queue window.
- Group the `Member Alerts` shortcut by alert code and show the number of unique affected members, for example `Outstanding Invoices — 4 members`. Clicking a group opens a member drill-down dialog with the existing per-alert Acknowledge action and, for authorized O1 rows, the permission-gated invoice-detail action.

## Verification

- Preserve the monitor frontend contract and read-model tests.
- Verify JavaScript syntax, XML module upgrade, `git diff --check`, and the live 1536×1024 dashboard.
- Add a frontend contract for the 1180×820 scaled-canvas breakpoint, then verify a live iPad Air landscape capture has no document-level horizontal or vertical overflow and includes the footer within the viewport.
- Add contracts proving the Allow Gym hint is absent, the `Check-In History` heading is present, the history section is outside the primary area, and the renderer selects six records.
- Add contracts proving the separate current panel is absent, actions are rendered beside the detail grid inside the member card, every unresolved latest-check-in alert renders below without a `Current Check-In Alerts` heading, and unavailable reference sample fields are not invented.
- Add read-model coverage for the effective next-package expiry and frontend contracts for the reordered metadata, aligned name/action tracks, compact alert spacing, full-width metadata track, and enlarged ribbon.
- Add frontend contracts for the full-width metadata row, larger latest-alert typography, and conditional 24-hour Member Alerts panel.
- Add frontend contracts for grouped alert counts, the member drill-down dialog, and preservation of the per-member acknowledgement and financial-detail controls.
- Confirm that backend chrome is hidden, the queue renders four cards, alert rows render, and the Allow Gym control remains capability-gated.
