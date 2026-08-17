# Amore Module Ownership Adjustment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the approved kiosk/monitor plan while keeping member check-in domain behavior in `am_fitness_kiosk` and all staff-monitor interfaces in `am_fitness_monitor`.

**Architecture:** `am_fitness_kiosk` remains the source of truth and exposes private transition/projection primitives. `am_fitness_monitor` extends the kiosk models with secured staff RPC methods and owns monitor groups, record rules, projections, and presentation. The dependency remains one-way from monitor to kiosk.

**Tech Stack:** Odoo 16, Python ORM, PostgreSQL locking, Odoo bus, legacy Odoo JavaScript monitor assets, TransactionCase/SavepointCase/HttpCase/QUnit.

## Global Constraints

- Preserve every non-negotiable product decision and exact value in the authoritative implementation plan.
- `am_fitness_monitor` must depend on `am_fitness_kiosk`; `am_fitness_kiosk` must never depend on `am_fitness_monitor`.
- Public kiosk responses and bus invalidations retain their approved minimal schemas.
- No new dependency, QR format, device-authentication model, deletion path, or frontend rewrite.
- Use test-driven development and the supplied Lore commit protocol.

---

### Task A: Finish kiosk-owned Orange domain rules

**Files:**

- Modify: `custom/am_fitness_kiosk/models/checkin_alert_service.py`
- Modify: `custom/am_fitness_kiosk/models/service_package.py`
- Modify: `custom/am_fitness_kiosk/models/package_usage.py`
- Test: `custom/am_fitness_kiosk/tests/test_alert_o1_invoice.py`
- Test: `custom/am_fitness_kiosk/tests/test_alert_o2_birthday.py`
- Test: `custom/am_fitness_kiosk/tests/test_alert_o6_referral.py`
- Test: `custom/am_fitness_kiosk/tests/test_alert_o3_package.py`
- Test: `custom/am_fitness_kiosk/tests/test_alert_o4_locker.py`
- Test: `custom/am_fitness_kiosk/tests/test_alert_o5_first_package.py`

**Interfaces:** Evaluators store privacy-safe alert summaries only. O1 live invoice rows are deliberately excluded here and exposed by the secured monitor extension in Task B.

- [ ] Implement Tasks 11–13 from the authoritative plan with their exact boundary and concurrency tests.
- [ ] Keep evaluator storage and scan-phase invocation in `am_fitness_kiosk`.
- [ ] Run each focused test set and the complete kiosk suite after each task.
- [ ] Use the authoritative Task 11–13 commit subjects and Lore bodies.

### Task B: Move staff-facing interfaces into the monitor addon

**Files:**

- Create: `custom/am_fitness_monitor/models/member_checkin.py`
- Create: `custom/am_fitness_monitor/security/monitor_security.xml`
- Modify: `custom/am_fitness_monitor/security/ir.model.access.csv`
- Modify: `custom/am_fitness_monitor/__manifest__.py`
- Modify: `custom/am_fitness_kiosk/models/member_checkin.py`
- Modify: `custom/am_fitness_kiosk/security/kiosk_monitor_security.xml`
- Modify: `custom/am_fitness_kiosk/security/ir.model.access.csv`
- Test: `custom/am_fitness_monitor/tests/test_monitor_read_model.py`
- Test: `custom/am_fitness_monitor/tests/test_monitor_security.py`
- Test: `custom/am_fitness_kiosk/tests/test_allow_gym_grant.py`
- Test: `custom/am_fitness_kiosk/tests/test_checkin_sync.py`

**Interfaces:** The monitor extension exposes the seven approved public staff methods. Kiosk retains private locked transitions and safe serialization used by those methods.

- [ ] First write failing ownership tests proving the public monitor methods and groups are absent when only kiosk is installed and present when monitor is installed.
- [ ] Write failing branch, capability, financial-detail, optimistic-version, and paging tests in `am_fitness_monitor`.
- [ ] Extract existing kiosk public Allow Gym and sync methods into private domain primitives without changing transition behavior.
- [ ] Implement monitor-owned RPC wrappers and move monitor groups, record rules, ACLs, and monitor page-size configuration.
- [ ] Assert kiosk has no dependency, XML reference, or Python import pointing to `am_fitness_monitor`.
- [ ] Run both complete addon suites and commit with the authoritative Task 14 subject and Lore body.

### Task C: Finish each presentation in its owning addon

**Files:**

- Modify: existing `custom/am_fitness_monitor/static/src/` monitor assets and monitor views
- Modify: `custom/am_fitness_monitor/__manifest__.py`
- Modify: existing `custom/am_fitness_kiosk/static/src/js/fitness_main_menu.js`
- Modify: `custom/am_fitness_kiosk/controllers/main.py`
- Test: module-local backend/frontend tests

**Interfaces:** Monitor assets call only monitor-owned staff RPCs. Kiosk assets call only the safe kiosk scan endpoint.

- [ ] Implement authoritative Task 15 entirely in `am_fitness_monitor`.
- [ ] Implement authoritative Task 16 entirely in `am_fitness_kiosk`.
- [ ] Run focused frontend/backend tests and use the authoritative Task 15 and Task 16 commit subjects.

### Task D: Migration and integration verification

**Files:**

- Create/modify: `custom/am_fitness_kiosk/hooks.py`
- Test: `custom/am_fitness_kiosk/tests/test_checkin_migration.py`
- Test: cross-addon end-to-end tests in the owning module
- Create/update: operational documentation under `docs/`

**Interfaces:** Migration changes kiosk-owned durable records only. End-to-end tests access staff functionality through the monitor extension.

- [ ] Implement authoritative Task 17 in `am_fitness_kiosk`.
- [ ] Implement authoritative Task 18 with explicit module-boundary assertions.
- [ ] Run upgrade/migration twice, query-plan and sensitive-log checks, full suites, and static checks.
- [ ] Use the authoritative Task 17 and Task 18 commit subjects and Lore bodies.
