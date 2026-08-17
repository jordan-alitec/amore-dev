## Match the monitor prototype and streamline alert triage

Datetime: 2026-07-20 00:05:43 +08

What changed:
- Rebuilt the monitor dashboard around the supplied prototype and kept the
  complete composition visible at iPad Air landscape resolution.
- Embedded conditional front-desk actions beside member details, expanded
  check-in history to six full-width records, and added secured next-package
  expiry metadata.
- Limited the alert summary to unresolved check-ins from the latest fixed 24
  hours, grouped alerts by type and unique member count, and added member-list
  drill-down with acknowledgement, protected invoice, and member-form actions.
- Applied the requested alert labels and removed empty action headings and
  controls when a check-in needs no front-desk intervention.
- Bumped the module version from `16.0.0.0.0.12` to `16.0.0.0.0.13`.

Why it changed:
- Front-desk staff need a single-screen monitor that mirrors the approved
  prototype while making current exceptions faster to review and resolve.

Files touched:
- `__manifest__.py`
- `models/member_checkin.py`
- `static/src/css/monitor_style.css`
- `static/src/js/monitor_mode.js`
- `static/src/xml/monitor_templates.xml`
- `tests/test_monitor_frontend_contract.py`
- `tests/test_monitor_read_model.py`
- `patch-log.md`
- `docs/superpowers/plans/2026-07-19-static-prototype-monitor.md`
- `docs/superpowers/specs/2026-07-19-static-prototype-monitor-design.md`

## Present linked activities and branch alert work as staff-facing cards

Datetime: 2026-07-17 13:06:00 +08

What changed:
- Projected the earliest Class or PT booking already linked to each check-in as
  one normalized next activity, including late PT and R1 class records.
- Replaced R1-specific class and late-minute display fields with next-activity
  name, type, and start time throughout the latest and queue views.
- Kept R1, O1, and O2 as internal rule and filter identifiers while hiding
  those raw codes from staff-facing badges, cards, and filter labels.
- Returned a separate, branch-scoped 24-hour alert work queue containing all
  check-ins with unacknowledged alerts, independent of check-in queue filters.
- Grouped the Member Alerts panel by check-in, with all unresolved alerts,
  semantic titles, safe details, acknowledgement actions, and protected
  invoice actions. A check-in card disappears after its final alert is
  acknowledged.
- Bumped the module version from `16.0.0.0.0.10` to `16.0.0.0.0.12`.

Why it changed:
- Front desk staff need a consistent view of the activity related to a scan
  and every unresolved branch alert that can be understood without internal
  rule codes.

Files touched:
- `__manifest__.py`
- `models/member_checkin.py`
- `static/src/js/monitor_mode.js`
- `static/src/xml/monitor_templates.xml`
- `static/src/css/monitor_style.css`
- `tests/test_kiosk_monitor_end_to_end.py`
- `tests/test_monitor_frontend_contract.py`

## Open every authorized branch from the monitor menu

Datetime: 2026-07-16 14:15:00 +08

What changed:
- Listed every company authorized on the staff user while highlighting the
  branch active in Odoo's current `cids` context.
- Replaced the stale login-time `user_companies.current_company` source with
  the active allowed-company context.
- Prepared the selected dashboard route before Odoo's supported company reload
  so choosing another branch opens its monitor immediately.
- Preserved the existing active-company set and added only the selected branch
  instead of silently activating every authorized company.
- Bumped the module version from `16.0.0.0.0.9` to `16.0.0.0.0.10`.

Why it changed:
- The Check-In Monitor menu remained on the login-time branch after staff
  switched companies, and it exposed only one branch card.

Files touched:
- `__manifest__.py`
- `static/src/js/monitor_mode.js`
- `static/tests/monitor_mode_tests.js`

## Recover missed alert acknowledgements through the branch cursor

Datetime: 2026-07-16 10:11:17 +08

What changed:
- Returned authorized branch policy with the existing queue projection and
  applied it to initial merging, cursor page size, and client retention.
- Advanced the parent check-in version and synchronization sequence exactly
  once when an alert is first acknowledged.
- Kept bus messages as six-field invalidations and recovered missed events
  through `monitor_sync`.
- Consumed kiosk-owned package eligibility in the bounded priority query
  without adding an eighth staff RPC.
- Authorized monitor bus subscriptions through the same capability/current-
  branch policy as staff RPCs.
- Reused the accounting-aware financial capability for UI projection and
  rendered the server-configured recent-window policy in the empty state.
- Bumped the module version from `16.0.0.0.0.8` to `16.0.0.0.0.9`.

Why it changed:
- Branch settings and audit-only child changes must be visible consistently to
  every monitor client, including clients that miss or reorder bus events.

Files touched:
- `__manifest__.py`
- `models/member_checkin.py`
- `static/src/js/monitor_mode.js`
- `static/tests/monitor_mode_tests.js`
- `tests/test_monitor_read_model.py`

## Kiosk Front Desk Monitor

Datetime: 2026-06-04 15:31:53 +08

What changed:
- Added live `member.checkin` bus notifications for branch-specific kiosk monitor updates.
- Added a branch monitor snapshot payload with latest check-in, recent check-ins, member profile picture, last check-in, and package expiry alerts.
- Refined the monitor dashboard into an Amore-style front desk screen.
- Bumped the `am_fitness_monitor` manifest version.

Why it changed:
- Front desk users need to see member kiosk check-ins immediately per branch, including alerts for expiring packages and member profile details.

Files touched:
- `models/__init__.py`
- `models/class_booking.py`
- `models/member_checkin.py`
- `static/src/js/monitor_mode.js`
- `static/src/xml/monitor_templates.xml`
- `static/src/css/monitor_style.css`
- `__manifest__.py`

## Secure branch-scoped monitor backend

Datetime: 2026-07-15 23:18:48 +08

What changed:
- Added monitor-owned groups, read-only ACLs/rules, and seven secured RPCs.
- Added safe queue/detail/sync/alert/invoice projections and monitor settings.
- Removed arbitrary bus polling, diagnostic RPCs, and sudo-heavy snapshots.
- Added an idempotent Allow Gym XML-ID/membership migration.
- Bumped the module version from `16.0.0.0.0.3` to `16.0.0.0.0.4`.

Why it changed:
- Staff reads and actions must be capability-checked, current-company scoped,
  privacy-safe, and owned by the monitor addon.

Files touched:
- `__manifest__.py`
- `migrations/`
- `models/`
- `security/`
- `tests/`
- `views/`

## Review hardening for monitor privacy, priority, and authorization

Datetime: 2026-07-15 23:36:00 +08

What changed:
- Made queue priority exact for live R1 blocks with a branch-eligible package
  and unexpired R1 grants waiting for rescan.
- Moved queue ordering and limiting into one deterministic bounded database
  query.
- Required both monitor financial capability and an ordinary accounting read
  group before live invoice projection.
- Added regression coverage for every public RPC, all cross-branch actions,
  direct base-user denial, stale versions, invoice schema/cap/company rules,
  two-transaction acknowledgement, bus exclusivity, XML-ID ownership, and
  membership-preserving idempotent migration.
- Bumped the module version from `16.0.0.0.0.4` to `16.0.0.0.0.5`.

Why it changed:
- Independent review found remaining privacy exposure, state-only queue
  priority, unbounded queue materialization, and missing security regressions.

Files touched:
- `__manifest__.py`
- `models/member_checkin.py`
- `tests/`
## 2026-07-16 - Verify the complete kiosk and monitor workflow

Datetime: 2026-07-16 01:40:08 +08

What changed:
- Added cross-addon end-to-end, rollback, lost-event recovery, committed-cursor
  concurrency, permanent-retention, and log-privacy regressions.
- Sanitized the monitor-compatible gym effect log.
- Bumped the module version from `16.0.0.0.0.5` to `16.0.0.0.0.6`.

Why it changed:
- The final release boundary needs executable evidence through the real kiosk
  effects and public monitor APIs without coupling monitor behavior into the
  kiosk addon.

Files touched:
- `__manifest__.py`
- `models/service_package.py`
- `tests/__init__.py`
- `tests/test_kiosk_monitor_end_to_end.py`
## 2026-07-16 - Restore one-way package ownership and broaden privacy checks

Datetime: 2026-07-16 01:58:15 +08

What changed:
- Removed the monitor copy of the kiosk-owned package deduction effect.
- Added boundary, structural log-safety, and runtime sentinel regressions across
  the executed addon dependency paths.
- Bumped the module version from `16.0.0.0.0.6` to `16.0.0.0.0.7`.

Why it changed:
- Monitor is a presentation/security dependent and must not override domain
  package effects or leave dependency logs outside privacy verification.

Files touched:
- `__manifest__.py`
- `models/__init__.py`
- removed `models/service_package.py`
- `tests/test_kiosk_monitor_end_to_end.py`
- `tests/test_monitor_installation.py`

## 2026-07-16 - Restrict logger metadata expressions

Datetime: 2026-07-16 02:16:04 +08

What changed:
- Limited structural logger `getattr` allowance to the literal evaluator
  `__name__` diagnostic and added a regression rejecting record names.
- Bumped the module version from `16.0.0.0.0.7` to `16.0.0.0.0.8`.

Why it changed:
- Arbitrary attribute lookup could otherwise weaken the privacy guard for
  member, membership, or financial fields.

Files touched:
- `__manifest__.py`
- `tests/test_kiosk_monitor_end_to_end.py`
