# Monitor Dashboard Visual Design

## Purpose

Apply the approved front-desk dashboard design to the existing Odoo monitor
without changing check-in orchestration, alert evaluation, or staff capability
boundaries.

## Layout

- A compact header contains the Amore brand, selected branch, live indicator,
  current local time, business date, and refresh control.
- The primary content uses a three-column grid: latest check-in; current
  check-in alerts and staff actions; branch summary plus global member alerts.
- The lower area renders four compact check-in queue cards and a complete-list
  disclosure control.
- Cards use the supplied rounded white-panel styling, soft status colours,
  semantic icons, and warning/success/blocked ribbons.

## Data and safety

- Existing server-authoritative monitor projections remain the only data source.
- Branch summary derives only from the current queue and its presentation state.
- The UI hides screenshot-only information that has no authoritative monitor
  field; it does not invent package expiry, visit count, or payment totals.
- Existing member navigation, Allow Gym actions, acknowledgement, and protected
  overdue-invoice navigation stay intact.

## Verification

- Contract tests assert the new layout anchors and four-card queue.
- QUnit covers summary aggregation and presentation classes.
- The monitor module upgrades successfully and is visually checked at localhost.
