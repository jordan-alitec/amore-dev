# Monitor Alert Card Parity Design

## Goal

Make the Member Alerts work queue visually consistent with the existing monitor
surfaces without changing alert selection, acknowledgement, or access control.

## Layout

The `o_kiosk_monitor_alerts` panel will use the same fixed desktop height as
`o_kiosk_monitor_latest`. Its card list will scroll inside that bounded panel,
so multiple unresolved alerts do not expand the dashboard or displace the
24-hour queue.

Each unresolved-check-in entry will reuse the `o_kiosk_monitor_recent` card
composition: member avatar, member name, compact check-in/activity summary,
and status badge. The alert-specific content is limited to an `Acknowledge`
button for each unresolved alert. Acknowledging the final alert continues to
remove the entry from the work queue immediately.

## Constraints

The secured `alert_items` response, alert grouping, semantic titles, financial
details access, acknowledgement RPC, and branch/window scoping remain
unchanged. This is a presentation-only change in `am_fitness_monitor`.

## Verification

A frontend contract test will require the shared recent-card class and the
fixed-height/scrolling alert-panel selectors. Focused monitor tests plus XML,
JavaScript, and stylesheet syntax checks will validate the update.
