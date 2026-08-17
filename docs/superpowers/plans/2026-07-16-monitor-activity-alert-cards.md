# Monitor Activity and Alert Cards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show the Class or PT activity linked to a check-in, hide raw R1/O1/O2 codes and late-minute text, and render member alerts as cards.

**Architecture:** Add one normalized `next_activity` projection in the monitor model using only bookings already linked to the check-in. Keep internal alert codes in the secured data contract for rules and actions, while legacy JavaScript maps them to semantic titles and CSS supplies card presentation.

**Tech Stack:** Odoo 16 ORM and TransactionCase tests, legacy Odoo JavaScript widgets, QWeb XML, CSS.

## Global Constraints

- Change monitor projection and presentation only in `am_fitness_monitor`.
- Include Class and PT activities; exclude Wellness and other services.
- PT may be displayed after its start and never participates in R1 blocking.
- Preserve internal alert identifiers, filtering, auditing, acknowledgement, financial authorization, synchronization, and branch security.
- Do not render R1, O1, O2, or late-minute calculations in the monitor UI.
- Add no dependency and do not modify public kiosk responses or domain effects.

---

### Task 1: Normalize the linked Class/PT activity projection

**Files:**
- Modify: `custom/am_fitness_monitor/models/member_checkin.py`
- Test: `custom/am_fitness_monitor/tests/test_monitor_read_model.py`

**Interfaces:**
- Consumes: existing `class_booking_ids`, `trainer_booking_ids`, and `r1_class_booking_id` relations.
- Produces: `_monitor_next_activity() -> dict | False` and `next_activity` with `type`, `name`, and `start_at`.

- [ ] **Step 1: Write failing projection tests**

Create linked Class and PT bookings and assert the earliest candidate is returned, late PT remains visible, R1 uses `r1_class_booking_id`, and an unlinked check-in returns `False`.

```python
detail = checkin.with_user(self.user).with_company(self.branch).monitor_get_detail()
self.assertEqual(detail["next_activity"], {
    "type": "pt",
    "name": "Personal Training",
    "start_at": pt_booking.datetime_start,
})
self.assertNotIn("minutes_late", detail)
```

- [ ] **Step 2: Run focused tests and confirm failure**

Run the monitor read-model test through the configured Odoo service. Expected: failure because `next_activity` is absent.

- [ ] **Step 3: Implement the minimal projection helper**

Build candidates from linked bookings, include the R1 booking, discard missing timestamps, sort by `(start_at, type, id)`, return the first dictionary, and replace the old presentation fields.

```python
def _monitor_next_activity(self):
    self.ensure_one()
    candidates = []
    class_bookings = self.class_booking_ids | self.r1_class_booking_id
    for booking in class_bookings:
        if booking.class_start_datetime:
            schedule = booking.class_schedule_id
            candidates.append((booking.class_start_datetime, "class", booking.id, {
                "type": "class",
                "name": schedule.class_id.name if schedule.class_id else _("Class"),
                "start_at": booking.class_start_datetime,
            }))
    for booking in self.trainer_booking_ids:
        if booking.datetime_start:
            candidates.append((booking.datetime_start, "pt", booking.id, {
                "type": "pt",
                "name": _("Personal Training"),
                "start_at": booking.datetime_start,
            }))
    return min(candidates, key=lambda candidate: candidate[:3])[3] if candidates else False
```

- [ ] **Step 4: Re-run focused read-model tests**

Expected: new activity tests and existing projection/security tests pass.

### Task 2: Render semantic activity and alert cards

**Files:**
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Modify: `custom/am_fitness_monitor/static/src/xml/monitor_templates.xml`
- Modify: `custom/am_fitness_monitor/static/src/css/monitor_style.css`
- Test: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`

**Interfaces:**
- Consumes: `record.next_activity`, existing alerts, and secured actions.
- Produces: semantic alert titles, activity metadata, and card markup without visible R1/O1/O2 codes.

- [ ] **Step 1: Write failing static contract tests**

```python
self.assertIn("record.next_activity", source)
self.assertNotIn(".text(alert.code)", source)
self.assertNotIn("Minutes late", source)
self.assertIn("Outstanding invoice", source)
self.assertIn("Member birthday", source)
```

Also assert XML labels omit raw R1/O1/O2 prefixes while retaining their option values.

- [ ] **Step 2: Run contract tests and confirm failure**

Expected: failures on the current R1-specific fields and text-row alerts.

- [ ] **Step 3: Implement semantic helpers and card rendering**

```javascript
var ALERT_TITLES = {
    R1: 'Late class arrival',
    O1: 'Outstanding invoice',
    O2: 'Member birthday',
};

function getAlertTitle(alert) {
    return ALERT_TITLES[alert.code] || alert.staff_message || 'Member alert';
}
```

Render `next_activity.name`, `Next activity`, and `Activity start`; remove late-minute rendering. Render each alert as `o_monitor_alert_card`, retain acknowledgement and secured invoice actions, hide R1/O1/O2 badges, and change filter labels while preserving values.

- [ ] **Step 4: Add focused card styling**

Style `.o_monitor_alert_cards`, `.o_monitor_alert_card`, `.o_monitor_alert_card_header`, `.o_monitor_alert_card_details`, and `.o_monitor_alert_card_actions` using the existing monitor palette and responsive layout.

- [ ] **Step 5: Re-run frontend contract tests**

Expected: semantic-label, hidden-code, no-late-minute, and existing RPC tests pass.

### Task 3: Regression verification and commit

**Files:**
- Modify: `custom/am_fitness_monitor/__manifest__.py`
- Modify: `custom/am_fitness_monitor/patch-log.md`

**Interfaces:**
- Consumes: Tasks 1 and 2.
- Produces: verified monitor behavior and a Lore-compliant commit.

- [ ] **Step 1: Update the monitor patch log**

Record the normalized Class/PT projection, hidden codes, removed late-minute display, and card-based Member Alerts.
Increment the monitor module version from `16.0.0.0.0.10` to `16.0.0.0.0.11` so upgraded deployments invalidate the asset contract.

- [ ] **Step 2: Run focused static and Odoo tests**

Run frontend contract and monitor read-model suites. Expected: zero failures.

- [ ] **Step 3: Run static verification**

```bash
git diff --check
rg -n "Minutes late|minutes late|text\(alert\.code\)" custom/am_fitness_monitor/static/src
```

Expected: clean diff check and no outdated rendering matches.

- [ ] **Step 4: Commit scoped files only**

Use a Lore-compliant Conventional Commit. Do not stage pre-existing unrelated kiosk changes.

### Task 4: Provide and render the branch alert work queue

**Files:**
- Modify: `custom/am_fitness_monitor/models/member_checkin.py`
- Modify: `custom/am_fitness_monitor/static/src/js/monitor_mode.js`
- Test: `custom/am_fitness_monitor/tests/test_monitor_read_model.py`
- Test: `custom/am_fitness_monitor/tests/test_monitor_frontend_contract.py`

**Interfaces:**
- Consumes: `monitor_get_queue(branch_id, filters, limit)`, the existing safe
  check-in projection, and authoritative acknowledgement responses.
- Produces: response key `alert_items: list[dict]` and browser map
  `alertRecordsById` containing only unresolved records from the selected
  branch's configured active window.

- [ ] **Step 1: Write failing queue and frontend contract tests**

Create check-ins in the selected branch with unresolved, fully acknowledged,
expired, and other-branch alerts. Assert that `alert_items` returns only the
unresolved records in the active window and does not change when queue filters
are applied.

```python
unfiltered = self._queue()
filtered = self._queue(filters={"state": "success"})
self.assertEqual(
    [row["checkin_id"] for row in unfiltered["alert_items"]],
    [unresolved.id],
)
self.assertEqual(
    [row["checkin_id"] for row in filtered["alert_items"]],
    [unresolved.id],
)
```

The static test must assert `alert_items`, `alertRecordsById`, and unresolved
alert filtering appear in the monitor source.

- [ ] **Step 2: Run the focused tests and confirm failure**

Run the named monitor read-model and frontend-contract tests through Odoo.
Expected: `KeyError: 'alert_items'` and absent client work-queue state.

- [ ] **Step 3: Add the server-authoritative `alert_items` projection**

Run a branch- and cutoff-scoped query joining `member_checkin` to
`member_checkin_alert`, requiring `acknowledged_at IS NULL`, ordered by
`checkin_time DESC, id DESC`. Apply normal read rights and record rules before
returning safe projections; do not reuse user-selected queue filters.

```python
alert_records = self.browse(alert_record_ids)
alert_records.check_access_rights("read")
alert_records.check_access_rule("read")
return {
    "items": records._monitor_safe_projection_list(),
    "alert_items": alert_records._monitor_safe_projection_list(),
    "policy": self._monitor_policy_projection(branch),
}
```

- [ ] **Step 4: Maintain the independent browser map**

Initialize `alertRecordsById`. Load `response.alert_items` into it. Every
authoritative record merge must remove records outside the active branch/window
or without unacknowledged alerts, and otherwise replace the record. This makes
the final acknowledgement remove the entire check-in card without a new RPC.

```javascript
_mergeAlertRecord: function (record) {
    var id = asInteger(record && record.checkin_id);
    if (!id || asInteger(record.branch_id) !== this.branch_id ||
            !this._hasUnacknowledgedAlerts(record)) {
        delete this.alertRecordsById[id];
        return;
    }
    this.alertRecordsById[id] = record;
}
```

- [ ] **Step 5: Render one card per unresolved check-in**

Sort `alertRecordsById` by newest check-in first, filter each record to its
unacknowledged alerts, and render member identity, check-in time, next activity,
and nested alert rows/actions. The empty state must say that there are no
unresolved alerts in the active window. Keep acknowledgement and invoice
buttons wired to their existing secured handlers.

- [ ] **Step 6: Re-run focused tests and full monitor tag excluding the known deleted-migration fixture**

Expected: all new queue/card tests pass. The complete monitor tag may exclude
`TestMonitorGroupMigration` only while the user-owned deleted kiosk migration
fixture remains absent; record that limitation in final verification.
