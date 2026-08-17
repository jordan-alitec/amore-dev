# Monitor Allowed Branches Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show every allowed company in the Check-In Monitor menu and safely switch Odoo's current company before opening a non-current branch monitor.

**Architecture:** A pure projection helper derives ordered branch cards from the Odoo session. The existing legacy action prepares the selected dashboard hash route, then uses Odoo's supported `session.setCompanies()` transition so the mandatory reload starts under the selected company.

**Tech Stack:** Odoo 16 legacy JavaScript actions, `web.session`, QUnit, jQuery.

## Global Constraints

- Keep `am_fitness_monitor` responsible for monitor presentation.
- Preserve current-company consistency in all server RPC and WebSocket checks.
- Add no dependency and do not change public kiosk behavior.
- Do not stage or modify unrelated kiosk migration work already present in the worktree.

---

### Task 1: Allowed-branch projection and switch flow

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Test: `custom/am_fitness_monitor/static/tests/monitor_mode_tests.js`
- Modify: `custom/am_fitness_monitor/patch-log.md`
- Modify: `custom/am_fitness_monitor/__manifest__.py`

**Interfaces:**
- Consumes: `session.user_companies.allowed_companies`, `session.user_context.allowed_company_ids`, `session.setCompanies(mainCompanyId, companyIds)`.
- Produces: `buildMonitorBranches(userCompanies, allowedCompanyIds) -> Array<{id, name, code, is_current}>` and `_prepareBranchDashboardRoute(branch)`.

- [x] **Step 1: Write the failing QUnit tests**

Add tests that expect `buildMonitorBranches()` to return every authorized
branch, use `allowed_company_ids[0]` rather than stale `current_company`, and
exercise non-current switching plus dashboard-route preparation through the
action methods.

- [x] **Step 2: Run the focused QUnit filter and verify RED**

Run the browser QUnit suite filtered to `Amore fitness monitor state`.
Expected: the new projection test fails because `buildMonitorBranches` is not
exported and the action still exposes only one branch.

- [x] **Step 3: Implement the minimal branch projection**

Add `buildMonitorBranches`, use it in `FitnessMonitorMode.init`, separate
dashboard opening into `_openBranchMonitor`, and call `session.setCompanies`
for a selected non-current branch after preparing the dashboard route.

- [x] **Step 4: Prepare the post-switch dashboard route**

Before calling `session.setCompanies`, merge the selected dashboard action and
safe branch parameters into the existing Odoo hash. Let Odoo perform its normal
reload and establish the selected company before the dashboard RPC executes.

- [x] **Step 5: Run focused QUnit and verify GREEN**

Run the same QUnit filter. Expected: all monitor tests pass with zero failures.

- [x] **Step 6: Verify the live Bugis-to-Hillion path**

Open `fitness_monitor_mode` under Bugis, select Hillion, wait for Odoo's reload,
and confirm the navbar, current branch card, and dashboard all identify Hillion.

- [x] **Step 7: Record and commit the fix**

Bump `am_fitness_monitor` from `.9` to `.10`, add a module-local patch-log
entry, stage only the monitor files and these two design artifacts, and create a
Lore-compliant commit describing the stale-session constraint and verification.
