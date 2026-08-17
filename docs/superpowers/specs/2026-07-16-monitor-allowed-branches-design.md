# Monitor Allowed Branches Design

## Goal

The Check-In Monitor menu must list every company in the signed-in user's
allowed-company set. The company currently active in Odoo is highlighted.
Selecting another allowed branch must switch Odoo's active company before the
branch dashboard opens.

## Cause

The existing landing action reads `session.user_companies.current_company`, a
session-information default that does not track later `cids` changes. It also
reduces `allowed_companies` to one card. Consequently, a user who starts in
Bugis and changes to Hillion can still see Bugis on the monitor landing page.

## Design

Build the branch cards from `session.user_companies.allowed_companies`, which
is the full company set authorized on the user. Use
`session.user_context.allowed_company_ids[0]` as the active company. Keep the
active multi-company order first, then append the remaining authorized
companies deterministically by name and ID. This is intentionally broader than
the active `cids` set but never broader than `res.users.company_ids`.

Clicking the active branch opens its dashboard immediately. Clicking another
branch first prepares the `fitness_monitor_dashboard` hash route with only the
selected branch's safe identity and presentation parameters, then calls Odoo
16's supported legacy `session.setCompanies(branchId, allowedIds)`. Odoo's
mandatory reload therefore starts directly on the dashboard after establishing
the selected branch as the current company. No cross-reload client state is
stored.

## Security

No server authorization is relaxed. The dashboard still requests exactly one
branch, and `member.checkin._get_authorized_monitor_branch()` still requires
that branch to be both in `res.users.company_ids` and equal to `env.company`.
WebSocket subscriptions remain branch- and current-company-authorized.

## Verification

QUnit covers ordered branch projection, stale `current_company` avoidance,
switch initiation for a non-current allowed branch, and dashboard-route
preparation before reload. Live verification reproduces Bugis-to-Hillion
switching through the Check-In Monitor menu and confirms both the Odoo navbar
and monitor dashboard show Hillion without activating unrelated branches.
