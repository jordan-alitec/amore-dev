# Monitor Activity and Alert Cards Design

## Goal

Make the staff check-in monitor describe the relevant Class or PT activity without exposing internal alert codes or late-minute calculations, and present member alerts as clear, actionable cards.

## Scope

This change is owned by `am_fitness_monitor`. It changes the secured monitor projection and its legacy JavaScript presentation. It does not change kiosk orchestration, check-in effects, R1 evaluation, PT eligibility, public kiosk responses, or stored alert/audit data.

The monitor will include Class and PT activities only. Wellness and other service bookings remain outside this display contract.

## Activity Projection

`member.checkin._monitor_safe_projection()` will expose a normalized `next_activity` object instead of requiring the browser to interpret R1-specific class fields. The object contains:

- `type`: `class` or `pt`
- `name`: a privacy-safe display name for the linked activity
- `start_at`: the activity start datetime

The projection considers bookings linked to the check-in through its existing Class and trainer-booking relations. For an R1-blocked check-in, the linked R1 class booking is also a candidate because no normal class effect relation is created. Candidates are ordered deterministically by start datetime, activity type, and record ID; the earliest is returned.

This is a check-in-relative projection, not a live search for the member's current bookings. Consequently, historical monitor rows cannot drift to unrelated future bookings. PT bookings remain valid display candidates after their start time and do not participate in R1 blocking.

If no linked Class or PT activity exists, `next_activity` is false and the monitor retains its existing generic Gym Access or Check-In description.

## Visible Labels and Codes

R1, O1, and O2 remain internal identifiers used by lifecycle rules, audit records, filtering, acknowledgement, and secured financial actions. Their raw codes will not be rendered in the monitor.

The UI will use semantic text instead:

- R1: `Late class arrival`
- O1: `Outstanding invoice`
- O2: `Member birthday`

Filter values may continue sending the internal codes to the backend, but their visible option labels will use the semantic text. Alert and status badges must not reveal R1, O1, or O2.

## Latest Check-In and Queue

When `next_activity` exists, the latest check-in panel shows its name and two metadata fields: `Next activity` and `Activity start`. The queue card uses the same normalized activity information in a compact form.

The monitor removes all `Minutes late` labels and calculated late-minute text. R1 state, Allow Gym availability, waiting-rescan behavior, and the original R1 audit meaning remain unchanged.

## Branch Alert Work Queue

The Member Alerts panel is a branch-wide work queue, not a projection of only the latest check-in. It includes every check-in in the selected branch's configured monitor window (24 hours by default) that has at least one unacknowledged alert.

The existing secured `monitor_get_queue()` response gains an `alert_items` collection. This collection is evaluated independently from the check-in queue's state, result, and alert filters, so filtering the visible queue cannot hide unresolved work. It uses the same authorized branch and server-side active-window cutoff as the normal queue. No new public RPC is introduced.

The browser maintains a separate authoritative map for alert-bearing check-ins. Initial queue loading populates the complete 24-hour alert work queue. Subsequent bus invalidations and cursor synchronization add, update, or remove records from that map. Records that age outside the active window are excluded during rendering.

The Member Alerts panel renders one card per check-in, newest first. Each card contains:

- the member name and check-in time;
- the normalized Class/PT activity when present;
- every unacknowledged alert for that check-in;
- semantic alert titles rather than raw codes;
- the existing staff-safe messages and relevant privacy-safe details;
- the existing acknowledgement action for each unresolved alert;
- the existing secured invoice-details action for O1 when the user has financial-detail capability.

Acknowledging an alert removes it from the card as soon as the authoritative action response is merged. A card with remaining unresolved alerts stays visible; acknowledging its final alert removes the entire check-in card immediately. Acknowledged alerts are not displayed in this work queue.

Blocking and Orange alerts receive distinct card styling without showing their internal identifiers. An empty work queue displays a positive message that no unresolved alerts remain in the current 24-hour window.

The browser continues to treat server responses as authoritative. No accounting rows are embedded in the queue projection, and no new `sudo()` access is introduced.

## Error Handling and Compatibility

Missing or deleted linked bookings produce no `next_activity`; they do not break queue rendering. Incomplete names fall back to `Class` or `Personal Training`. Invalid or missing timestamps omit the start-time row.

Alert work-queue records are branch-scoped and cutoff-scoped on the server. A record with no unacknowledged alerts is never returned in `alert_items`. The client repeats these checks when merging synchronization updates so stale, acknowledged, cross-branch, or expired records cannot remain visible.

For one deployment cycle, the browser may accept the old R1 class fields as a defensive fallback while the upgraded backend is loading. New rendering and tests use `next_activity` as the authoritative contract. Existing synchronization, optimistic locking, bus invalidation, and branch authorization remain unchanged.

## Verification

Backend tests will cover normalized Class, PT, late PT, R1 class, deterministic selection, missing-activity projections, complete branch/cutoff alert selection, filter independence, and exclusion of fully acknowledged check-ins. Frontend contract tests will verify semantic labels, removal of visible R1/O1/O2 codes, removal of late-minute rendering, grouped check-in cards, immediate removal after final acknowledgement, and preservation of acknowledgement and invoice-detail actions.

Focused Odoo monitor tests and static frontend tests will be run after implementation. Existing kiosk R1 and PT regression tests remain the authority for the unchanged domain behavior.
