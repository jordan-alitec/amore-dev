# Monitor History, Alerts, and Member Navigation

## Purpose

Keep the front-desk monitor compact while making the complete check-in history,
live unpaid-invoice detail, and member forms immediately reachable.

## Interaction design

- The inline recent-check-in area renders at most four records.
- A **See all** control opens an in-page modal containing every check-in that
  matches the active branch and filters. The modal reuses the existing recent
  card presentation rather than introducing a second data format.
- Alert cards retain only the semantic alert title, concise staff message, and
  acknowledgement action. They do not render raw `safe_details` values.
- An O1 invoice alert exposes a **View invoices** action only when the server
  has granted the financial-detail capability. It opens the existing live,
  branch-authorized overdue-invoice action in a new browser tab.
- Clicking a check-in or alert card's member area opens that member's existing
  `res.partner` form in a new tab. Buttons, links, selectors, and the history
  disclosure do not trigger card navigation.

## Boundaries and errors

- The queue and alert payloads remain authoritative; the browser never derives
  invoice, alert, or member-access data.
- New-tab links reuse Odoo actions and preserve the current company context.
- If an invoice action cannot be loaded, the monitor leaves the alert active
  and shows the existing non-blocking error notification.
- An empty history modal states that no check-ins match the current filters.

## Verification

- JavaScript tests cover four-record inline limiting, full-history disclosure,
  invoice action navigation, and member-card navigation without action-button
  propagation.
- Frontend contract tests assert the capped list, dialog, concise alert
  rendering, and new-tab actions.
