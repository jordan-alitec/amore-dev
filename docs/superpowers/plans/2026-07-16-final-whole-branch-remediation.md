# Final Whole-Branch Remediation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close every release-blocking whole-branch review finding while preserving kiosk domain ownership, monitor authorization/presentation ownership, and durable recovery.

**Architecture:** The public controller becomes a strict opaque-token adapter into kiosk-owned orchestration. All loaded compatibility callers converge on canonical typed terminal services; monitor consumes kiosk-owned policy surfaces and advances parent cursors for cross-client recovery.

**Tech Stack:** Odoo 16 Python/ORM/PostgreSQL, JSON routes, Owl/legacy widget JavaScript, QUnit, Docker Compose.

## Global Constraints

- Anonymous scans accept only `kq.` tokens and canonical UUID request IDs.
- Preserve authenticated internal plain-membership compatibility.
- Preserve the existing three-key public response and seven monitor RPCs.
- `checkin_id` carries `checkin_uuid`, never a numeric primary key.
- Kiosk owns check-in effects, alerts, package policy, and ownership migration.
- Monitor owns staff authorization, projections, cursor recovery, bus, and UI.
- Do not touch a non-test database, push, publish a PR, or add dependencies.
- Sanitized production-scale and hardware/network rehearsals remain NOT RUN.

---

### Task 1: Anonymous Boundary and Opaque Public Response

**Files:**
- Modify: `custom/am_fitness_kiosk/controllers/main.py`
- Modify: `custom/am_fitness_kiosk/models/res_partner.py`
- Modify: `custom/am_fitness_kiosk/models/checkin_orchestrator.py`
- Modify: `custom/am_fitness_kiosk/tests/test_kiosk_public_response.py`
- Modify: `custom/am_fitness_kiosk/tests/test_public_kiosk_controller.py`
- Modify: `custom/am_fitness_kiosk/tests/test_checkin_idempotency.py`

**Interfaces:**
- Consumes: `res.partner.kiosk_decrypt_qr_payload(token)` and `member.checkin.submit_kiosk_scan(member, branch, request_id)`.
- Produces: public `action_check_in(token, latitude, longitude, request_id)` with exactly `checkin_id/status/message`; `checkin_id: str|False` is the opaque check-in UUID.

- [ ] **Step 1: Write failing public-boundary tests**

Add controller/model tests that submit plain membership, call
`kiosk_find_similar_members`, omit/malformed/oversize the UUID, use expired or
wrong-branch/distant tokens, replay one UUID, and race the same UUID. Assert no
member PII/IDs and no duplicate effects.

- [ ] **Step 2: Run RED**

Run:

```bash
odoo --test-tags /am_fitness_kiosk:TestKioskPublicResponse,/am_fitness_kiosk:TestPublicKioskController,/am_fitness_kiosk:TestCheckinIdempotency
```

Expected: plain membership/search/UUID validation and numeric-ID assertions fail.

- [ ] **Step 3: Implement the strict adapter**

Remove anonymous member search from the allowlist. Require four public action
arguments and validate UUID with `uuid.UUID` canonical round-trip plus a fixed
maximum length before retry markers or model dispatch. Set an explicit public
context. In `action_check_in`, reject non-`kq.` identifiers under that context,
decode and revalidate the token in the same transaction, ensure decoded branch
and submitted coordinates match the active branch/distance contract, then call
`submit_kiosk_scan`. Leave internal `_action_check_in` compatibility private.

Change `_safe_response()` to:

```python
return {
    "checkin_id": self.checkin_uuid or False,
    "status": status,
    "message": message,
}
```

- [ ] **Step 4: Run GREEN and commit**

Run the focused tags above; expect zero failures/errors. Commit the security
boundary as a Lore fix.

---

### Task 2: Canonical Loaded Callers and Durable R1

**Files:**
- Modify: `custom/am_fitness_kiosk/models/member_checkin.py`
- Modify: `custom/am_fitness_kiosk/models/fitness_kiosk.py`
- Modify: `custom/am_fitness_kiosk/wizards/wiz_member_checkin.py`
- Modify: `custom/am_personal_trainer/models/trainer_booking.py`
- Modify: `custom/am_fitness_kiosk/models/checkin_orchestrator.py`
- Modify: `custom/am_fitness_kiosk/models/checkin_alert_service.py`
- Modify: `custom/am_fitness_kiosk/tests/test_checkin_orchestrator.py`
- Modify: `custom/am_fitness_kiosk/tests/test_r1_late_class.py`
- Create: `custom/am_fitness_kiosk/tests/test_legacy_entrypoints.py`

**Interfaces:**
- Produces: kiosk-private `member.checkin._record_manual_terminal(member, branch, checkin_type, effect_callback, scan_at=None)` that always terminally transitions around one canonical effect.
- Produces: `_persist_r1_block()` upserts one Red/blocking R1 occurrence before the parent transition.

- [ ] **Step 1: Write caller and R1 RED tests**

Exercise every loaded `fitness_kiosk`, wizard, compatibility, and PT caller.
Assert no effect-bearing pending rows, correct type/result/version/business date,
branch/package enforcement, R1/Orange coexistence, one R1 alert on replay, and
one minimal bus invalidation. Add PT duplicate-effect and failure rollback cases.

- [ ] **Step 2: Run RED**

Run the new caller class plus R1/orchestrator classes. Expected failures are
pending rows, missing R1 alert, and bypassed transitions/publication.

- [ ] **Step 3: Implement canonical services and delete dead engine**

Route member-facing compatibility through `submit_kiosk_scan`. Route genuine
staff-only effects through `_record_manual_terminal`; transition success/failure
with existing primitives and publish only after terminal state. Replace all
loaded `process_member_checkin` calls and delete it when `rg` shows no callers.
Upsert R1 with a deterministic occurrence key, `severity="red"`,
`is_blocking=True`, the approved safe message/detail fields, then transition.

- [ ] **Step 4: Run GREEN and commit**

Run caller/R1/orchestrator tags and `rg process_member_checkin`; expect zero
test failures and no loaded caller/definition. Commit as a Lore fix.

---

### Task 3: Dependency-Order Allow-Gym Ownership Migration

**Files:**
- Create: `custom/am_fitness_kiosk/migrations/16.0.0.0.0.18/pre-migrate.py`
- Modify: `custom/am_fitness_monitor/migrations/16.0.0.0.0.4/pre-migrate.py`
- Modify: `custom/am_fitness_monitor/tests/test_monitor_group_migration.py`
- Modify: `docs/kiosk-monitor-rollout-runbook.md`

**Interfaces:**
- Kiosk pre-migration moves/adopts the legacy group XML ID before removed-data cleanup.
- Monitor pre-migration idempotently accepts legacy, moved, partially moved, and current layouts.

- [ ] **Step 1: Write exact old-layout RED upgrade test**

Seed the prior kiosk XML ID, monitor target absence, direct user memberships,
and `res_groups_implied_rel`; execute kiosk then monitor migrations twice. Assert
one surviving target group/XML ID with all memberships and implied edges.

- [ ] **Step 2: Run RED**

Run the migration class. Expected failure: kiosk cleanup/order cannot preserve
the old ownership layout before monitor adoption.

- [ ] **Step 3: Implement pre-cleanup adoption**

Use SQL/`ir_model_data` operations safe before registry completion. Preserve the
group row and relations, make both migration functions independently
idempotent, and document only the proven dependency order.

- [ ] **Step 4: Run GREEN and commit**

Run focused migration and double invocation. Commit migration ownership with
its version runner as a Lore migration commit.

---

### Task 4: Monitor Policy, Ack Recovery, and Kiosk Package Predicate

**Files:**
- Modify: `custom/am_fitness_kiosk/models/service_package.py`
- Modify: `custom/am_fitness_monitor/models/member_checkin.py`
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Modify: `custom/am_fitness_monitor/tests/test_monitor_read_model.py`
- Modify: `custom/am_fitness_monitor/tests/test_monitor_sync.py`
- Modify: `custom/am_fitness_monitor/tests/test_monitor_security.py`
- Modify: `custom/am_fitness_monitor/static/tests/monitor_mode_tests.js`

**Interfaces:**
- Produces: kiosk-owned reusable SQL predicate/bounded selection matching `_monitor_can_allow_gym()`.
- Extends one existing queue/config projection with `policy: {active_hours, page_size}`.
- `monitor_acknowledge_alert(alert_id)` remains one of seven RPCs and advances parent cursor only on first acknowledgement.

- [ ] **Step 1: Write server/QUnit RED tests**

Cover active windows below/above 24 hours, page-size minimum/maximum, initial
merge, cursor paging, client cutoff, two-client missed bus recovery, duplicate
and concurrent acknowledgement, and every package eligibility boundary against
both queue priority and kiosk grant policy.

- [ ] **Step 2: Run RED**

Run focused monitor backend tags and Chrome QUnit. Expected failures are fixed
24-hour/200 client constants, stale second-client alert, and duplicated SQL
policy ownership.

- [ ] **Step 3: Implement shared policy and cursor-visible ack**

Expose normalized policy through an existing authorized response and consume it
through all JS merge/sync/filter paths. Under `FOR UPDATE` parent locking,
acknowledge once, allocate parent sync sequence, increment parent version, and
publish the existing six-field payload. Move eligibility predicate/selection to
kiosk and make monitor query/order consume it without an eighth RPC or
unbounded ORM search.

- [ ] **Step 4: Run GREEN and commit**

Run backend and Chrome QUnit focused suites. Confirm seven RPCs and exact queue
ordering. Commit monitor recovery/policy as a Lore fix.

---

### Task 5: Versions, Evidence, and Final Gates

**Files:**
- Modify: `custom/am_fitness_kiosk/__manifest__.py`
- Modify: `custom/am_fitness_kiosk/patch-log.md`
- Modify: `custom/am_fitness_monitor/__manifest__.py`
- Modify: `custom/am_fitness_monitor/patch-log.md`
- Modify: `custom/am_personal_trainer/__manifest__.py`
- Create: `custom/am_personal_trainer/patch-log.md` if absent
- Create: `custom/am_fitness_kiosk/migrations/16.0.0.0.0.18/post-migrate.py` if the ownership pre-migration needs a paired backfill
- Create: `custom/am_fitness_monitor/migrations/16.0.0.0.0.9/post-migrate.py` only if monitor persisted data changes require it
- Modify: `.superpowers/sdd/task-18-report.md`
- Modify: `.superpowers/sdd/task-18-draft-pr.md`
- Modify: `docs/kiosk-monitor-rollout-runbook.md`
- Modify: `docs/scripts/kiosk_monitor_query_plan.py` only if literal queue SQL changes

**Interfaces:**
- Produces: reproducible local evidence and honest NOT RUN external gaps.

- [ ] **Step 1: Bump each touched addon exactly one patch component**

Add local-time patch-log entries and versioned idempotent runners where upgrade
behavior changed.

- [ ] **Step 2: Run final verification**

Run browser QUnit for kiosk and monitor; combined, kiosk-only, fresh kiosk-only,
old-layout upgrade, double migration/backfill, privacy/static/outdated scans,
and exact queue plans. Every local gate must have zero failures/errors.

- [ ] **Step 3: Update evidence artifacts**

Record exact commands, counts, versions, durations, plan output, and retained
external NOT RUN gaps. Do not claim deployment, push, PR publication, hardware,
or sanitized production evidence.

- [ ] **Step 4: Final review and commit**

Run `py_compile`, `git diff --check`, manifest/migration consistency, logger AST
scan, public allowlist scan, numeric-ID response scan, loaded legacy-caller
scan, and container cleanup. Commit final docs/version evidence with Lore
trailers and report every hash.
