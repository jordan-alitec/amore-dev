# Kiosk Monitor and Allow Gym Rollout Runbook

## Scope and ownership

`am_fitness_kiosk` owns the durable `member.checkin`/alert records, scan
orchestration, R1 and Allow Gym state machine, package effects, migrations,
sequences, and minimal bus invalidation. `am_fitness_monitor` depends on kiosk
and owns all seven staff RPCs, capability/branch checks, projections, bus
consumption, recovery sync, and presentation. Kiosk must remain installable
without monitor.

```mermaid
flowchart LR
  QR["Physical QR scan"] --> K["Kiosk authoritative transaction"]
  K --> C["member.checkin + alerts/effects"]
  C --> B["Six-key branch invalidation"]
  B --> M["Monitor authoritative detail/sync"]
  M --> UI["Staff presentation"]
```

```mermaid
flowchart LR
  R1["R1: class late, no effects"] --> G["Staff Allow Gym grant only"]
  G --> W["Waiting for physical rescan"]
  W --> S["New request UUID scan"]
  S --> E["One gym/package/log effect"]
  E --> A["Consumed grant + retained R1 audit"]
```

## Safety gate and stop conditions

Never use the Compose default command: it targets a non-test database and
updates all modules. Local verification is restricted to `amore_kiosk_test`.
Production-shaped work requires an explicitly authorized sanitized clone:

```bash
DB=${TASK18_DB:?set TASK18_DB to the approved sanitized clone}
case "$DB" in
  amore_kiosk_task18_sanitized_*) ;;
  *) echo "Refusing non-Task18 database: $DB" >&2; exit 64 ;;
esac
```

Stop on a non-zero backup/restore check, unexpected `result_code IS NULL`
candidate, cross-branch anomaly, duplicate effect, source/effect count delta,
retention failure, raw QR/financial log value, or migration lock impact beyond
the deployment owner's window. Record backup/restore ID, maintenance-window
owner, rollback owner, image digest, and database identifier before starting.

## Versions and preflight

Local evidence on 2026-07-16: Odoo `16.0-20250909`, PostgreSQL `15.18`
(`150018`), Compose `2.40.3-desktop.1`, operation `16.0.0.0.0.31`, fitness
`16.0.1.0.29`, kiosk `16.0.0.0.0.18`, monitor `16.0.0.0.0.9`, personal trainer
`16.0.0.0.0.11`, locker `16.0.1.0.1`, and view access `16.0.1.0.21`.
Capture pre/post versions in the rollout artifact:

```sql
SHOW server_version;
SHOW server_version_num;
SELECT name, latest_version, state
FROM ir_module_module
WHERE name IN ('am_operation','am_fitness','am_fitness_kiosk',
               'am_fitness_monitor','am_locker','am_view_access')
ORDER BY name;
```

## Result-less candidate audit before migration

Do not upgrade until every row is reviewed. The migration test
`test_rollout_audit_lists_every_resultless_candidate_before_backfill` proves
the exact evidence query enumerates null-result candidates without mutation.
Export at least this triage first:

```sql
SELECT company_id, state, checkin_type, COUNT(*)
FROM member_checkin
WHERE result_code IS NULL
GROUP BY company_id, state, checkin_type
ORDER BY company_id, state, checkin_type;

SELECT id, company_id, partner_id, checkin_time, state, checkin_type,
       class_booking_id, gym_entry_log_id
FROM member_checkin
WHERE result_code IS NULL
ORDER BY id;
```

Rows without direct same-owner, same-branch terminal evidence are deliberately
classified `legacy/LEGACY_UNKNOWN`; never infer success from remarks. The final
`.16` local upgrade classified 24 committed concurrency-test artifacts unknown.
The final rolled-back audit found 16 synthetic result-less candidates. The
first direct invocation classified them unknown and the immediate second
invocation returned all-zero counters
(`/tmp/task18-backfill-twice-review-final.log`). This is test-data evidence only.

## Upgrade, repeatability, and rollback

1. Snapshot counts and stable hashes for check-ins, alerts, packages, package
   usages, class/PT/wellness bookings, gym usages/logs, bus rows, and mail.
2. Upgrade operation, fitness, kiosk, then monitor with an explicit database
   and capture wall time. Kiosk version `.18` must run first: its pre-migration
   adopts the interim `am_fitness_kiosk.group_kiosk_allow_gym` XML ID before
   removed-data cleanup. The monitor migration then idempotently accepts the
   adopted, legacy, or dual-group layout while preserving direct memberships
   and both directions of implied-group relations.
3. Invoke `backfill_historical_kiosk_data(env, batch_size=500)` again; all four
   counters must be zero.
4. Upgrade both addons a second time and compare snapshots.
5. Run anomaly, retention, query-plan, log, backend, and frontend checks below.

Task 18 ran two local addon upgrades successfully. Task 17 separately proved a
fresh dependency-first install, versioned upgrade, second direct invocation,
and second upgrade. A sanitized production-like rehearsal is **NOT RUN**.

Rollback never down-migrates classified audit data or deletes check-ins,
alerts, or grant history. Stop traffic and use only the deployment owner's
approved restore of the pre-upgrade backup. Application rollback must retain
the upgraded durable schema until compatibility is proven.

## Required local backend commands

```bash
set -o pipefail
BASE=/Users/jordan/Alitec/docker/odoo16/docker/amore/docker-compose.yml
OVERRIDE=/tmp/amore-kiosk-monitor-worktree.override.yml
DB=amore_kiosk_test
MODULES=am_operation,am_fitness,am_fitness_kiosk,am_fitness_monitor

docker compose -f "$BASE" -f "$OVERRIDE" run --rm web \
  odoo -c /etc/odoo/odoo.conf --stop-after-init \
  -d "$DB" -u "$MODULES" \
  --test-enable --test-tags /am_fitness_kiosk,/am_fitness_monitor \
  --log-level=test 2>&1 | tee /tmp/task18-combined-final-token-green.log

docker compose -f "$BASE" -f "$OVERRIDE" run --rm web \
  odoo -c /etc/odoo/odoo.conf --stop-after-init \
  -d "$DB" -u "$MODULES" --test-enable \
  --test-tags /am_fitness_monitor:TestKioskMonitorEndToEnd,/am_fitness_monitor:TestPublicAllowGymConcurrency,/am_fitness_monitor:TestKioskMonitorLogPrivacy \
  --log-level=test 2>&1 | tee /tmp/task18-e2e-final.log

docker compose -f "$BASE" -f "$OVERRIDE" run --rm web \
  odoo -c /etc/odoo/odoo.conf --stop-after-init \
  -d "$DB" -u am_operation,am_fitness,am_fitness_kiosk \
  --test-enable --test-tags /am_fitness_kiosk \
  --log-level=test 2>&1 | tee /tmp/task18-kiosk-only-final-token-green.log

for pass in 1 2; do
  docker compose -f "$BASE" -f "$OVERRIDE" run --rm web \
    odoo -c /etc/odoo/odoo.conf --stop-after-init \
    -d "$DB" -u "$MODULES" --log-level=info \
    2>&1 | tee "/tmp/task18-upgrade-${pass}.log"
done
```

For a read-only candidate audit and a deliberately rolled-back double
invocation:

```bash
docker compose -f "$BASE" -f "$OVERRIDE" run --rm web \
  odoo shell -c /etc/odoo/odoo.conf -d "$DB" \
  2>&1 <<'PY' | tee /tmp/task18-backfill-twice-review-final.log
from odoo.addons.am_fitness_kiosk.hooks import (
    _checkin_evidence_query,
    backfill_historical_kiosk_data,
)
query = _checkin_evidence_query(
    "therapy_order_id" in env["package.usage"]._fields
)
env.cr.execute(query, [0, 1000000])
rows = env.cr.dictfetchall()
print("CANDIDATES=%d" % len(rows))
print("CANDIDATE_IDS=%s" % [row["id"] for row in rows])
first = backfill_historical_kiosk_data(env, batch_size=500)
second = backfill_historical_kiosk_data(env, batch_size=500)
print("FIRST=%s" % first)
print("SECOND=%s" % second)
env.cr.rollback()
print("ROLLED_BACK=1")
PY
```

The last pre-closure review-remediation evidence is 485 combined post-tests (kiosk 402,
monitor 68) in 77.30 seconds and 435 kiosk-only post-tests (402 kiosk) in 85.14
seconds, with zero failures/errors in
`/tmp/task18-combined-final-token-green.log` and
`/tmp/task18-kiosk-only-final-token-green.log`. The dependency-order migration run
passed two cases in `/tmp/task18-monitor-group-migration-final.log`. The
rolled-back double invocation in `/tmp/task18-backfill-twice-review-final.log`
classified 16 synthetic candidates unknown on its first pass and returned
all-zero counters on its second pass.

The subsequent final review closed lifecycle-create/UUID guarding, O3 branch
isolation, mixed WebSocket channels, client-side active-window ageing, timing
constraints, and permission/package UI messaging. At the user's direction, the
commands in this runbook were not rerun after those edits. The final read-only
review included only `git diff --check`; the remaining gates stay mandatory
before deployment or merge approval.

## Query plans and index decision

Inventory `pg_indexes` for `member_checkin`, `member_checkin_alert`,
`service_package`, and `res_company_service_package_rel`. Run
`EXPLAIN (ANALYZE, BUFFERS, VERBOSE, SETTINGS)` for exact queue SQL (unfiltered,
alert-filtered, and highest-volume branch) and sync SQL at realistic cursors.

Capture the literal SQL executed by `monitor_get_queue`, including all
actionable-grant and branch-package predicates, for both unfiltered and alert
filtered variants:

```bash
export TASK18_BRANCH_ID=${TASK18_BRANCH_ID:?set a synthetic branch ID}
docker compose -f "$BASE" -f "$OVERRIDE" run --rm \
  -e TASK18_BRANCH_ID="$TASK18_BRANCH_ID" web \
  odoo shell -c /etc/odoo/odoo.conf -d "$DB" \
  < docs/scripts/kiosk_monitor_query_plan.py \
  2>&1 | tee /tmp/task18-query-plans-exact-review-final.txt
```

The final exact local capture used 107 synthetic check-ins. The full unfiltered
queue plan used a sequential scan and 29 kB quicksort in 0.074 ms; the exact O2
alert-filter variant used its indexed alert predicate and completed in
0.030 ms. The final installed versions recorded by the plan are
`.31/.29/.18/.9`. These small
synthetic plans are not predictive at production scale.
Representative high-volume plans, buffer behavior, estimates, row
distributions, and before/after index comparison on an authorized sanitized
database are **NOT RUN**. No composite/partial index was added.

## Integrity and retention checks

The following must return zero rows:

```sql
SELECT mc.id FROM member_checkin mc
JOIN gym_entry_log gel ON gel.id=mc.gym_entry_log_id
WHERE gel.branch_id IS DISTINCT FROM mc.company_id;

SELECT mc.id FROM member_checkin mc
JOIN package_usage pu ON pu.member_checkin_id=mc.id
JOIN gym_usage gu ON gu.package_usage_id=pu.id
WHERE gu.company_id IS DISTINCT FROM mc.company_id;

SELECT request_id, COUNT(*) FROM member_checkin
WHERE request_id IS NOT NULL GROUP BY request_id HAVING COUNT(*) > 1;
SELECT rescan_request_id, COUNT(*) FROM member_checkin
WHERE rescan_request_id IS NOT NULL GROUP BY rescan_request_id HAVING COUNT(*) > 1;

SELECT mc.id FROM member_checkin mc
WHERE mc.allow_gym_state='consumed' AND mc.origin_block_code='R1_CLASS_LATE'
AND NOT EXISTS (SELECT 1 FROM gym_entry_log gel WHERE gel.id=mc.gym_entry_log_id);
```

Compare all source/effect/alert/bus/mail counts before and after migration.
There is no check-in deletion cron; the only cron expires grants. Booking
removal now relies on normal relation cleanup and permanently retains the
check-in, alerts, version, sequence, result, and grant audit fields. Direct and
many-to-many relations to the deleted booking are detached, so the deleted
booking's relational provenance is intentionally no longer available.

## Security matrix

| Surface | Required enforcement |
|---|---|
| queue, sync, detail | monitor group, current authorized company, record rule |
| Allow Gym/cancel | monitor + Allow Gym group, current company, version, R1/state gate |
| acknowledge | monitor group, branch record, locked owned alert |
| invoice details | monitor + financial group + accounting ACL, current branch |
| public kiosk response | safe keys only; no alert details, membership, QR, finance |
| bus | exact six keys; branch-scoped hint only |
| delete | no monitor delete ACL; model-level check-in/alert denial |

## Sensitive-log and outdated-behavior review

Search raw QR patterns, membership/member identifiers, UUIDs, invoice/payment
fields, voucher/referral values, locker/package balances, and bank/account text
in captured output. Runtime sentinel coverage drives the real workflow with
synthetic member name, membership, request UUID, and financial amount values
and asserts that none occur in captured application logs.
Expected framework SQL error logging during the synthetic UUID uniqueness race
included a synthetic request UUID in PostgreSQL's rejected statement. This is
owned by Odoo's SQL error logger and cannot be suppressed locally without
hiding SQLSTATE evidence needed for retry verification. Application log calls
were sanitized across the executed `am_operation`, `am_fitness`, kiosk, and
monitor paths. The structural AST regression requires literal log templates and
permits only stable exception-class/function-name or aggregate-count arguments;
it is not an exact-string denylist.

The authoritative outdated search found only model retention overrides, test
cleanup, migration ambiguity tests, and inactive legacy kiosk assets excluded
by the manifest. No active token digest, override model, automatic approval
resume, two-minute polling, Kiosk Monitor package-exhausted action, deletion
cron, or old global bus publisher was found.

## Frontend and manual smoke

Chrome 150 ran monitor QUnit (30 tests, 117/117 assertions), kiosk scan-identity
QUnit (6 tests, 23/23 assertions), and kiosk safe-result QUnit (3 tests, 10/10
assertions). All three filters had zero failures, skips, or todos; a browser
screenshot was captured for the safe-result run. With only synthetic data,
capture the exact R1 public message, waiting-rescan/expiry,
authorized Orange details, and final gym success with the original-R1 badge.
Confirm disconnect/reconnect sync, branch denial, financial denial, one new
physical UUID, one effect, and unchanged class booking. Keyboard-wedge hardware
and a true network interruption remain external.

## Required matrix

`COMBINED` means the exact combined command above and
`/tmp/task18-combined-final-token-green.log`; `E2E` means the focused
command and `/tmp/task18-e2e-final.log`; `KIOSK` means the kiosk-only command
and `/tmp/task18-kiosk-only-final-token-green.log`.

| Authoritative case | Exact automated/manual evidence | Last command/artifact | Result | Limitation |
|---|---|---|---|---|
| Before class start | `TestR1LateClass.test_r1_uses_strict_greater_than_grace_boundary` | `KIOSK` | PASS locally | synthetic clock |
| Exactly at class start | same boundary method | `KIOSK` | PASS locally | synthetic clock |
| 9 minutes 59 seconds late | same boundary method | `KIOSK` | PASS locally | synthetic clock |
| Exactly 10 minutes late | `test_exactly_ten_minutes_late_runs_the_canonical_class_effect` | `KIOSK` | PASS locally | synthetic clock |
| Greater than 10 minutes late | `test_scan_one_millisecond_after_grace_is_blocked_end_to_end` | `KIOSK` | PASS locally | synthetic clock |
| Timezone/DST boundary | `test_r1_compares_stored_utc_across_a_dst_transition` | `KIOSK` | PASS locally | synthetic timezone |
| General gym scan with no class | `TestKioskMonitorEndToEnd.test_normal_class_and_gym_flows_reach_monitor_projection` | `E2E` | PASS locally | synthetic member |
| R1 never falls through to gym | `test_late_class_beyond_legacy_cutoff_blocks_before_every_effect` | `KIOSK` | PASS locally | none |
| R1 creates no class attendance | same method | `KIOSK` | PASS locally | none |
| R1 creates no package/gym effect | same method | `KIOSK` | PASS locally | none |
| Exact R1 public message | `TestKioskPublicResponse.test_public_r1_response_is_exact_and_private` | `KIOSK` | PASS locally | none |
| Allow Gym unavailable for non-R1 | `TestAllowGymGrant.test_grant_rejects_stale_version_second_grant_and_normal_failure` | `KIOSK` | PASS locally | none |
| Allow Gym unauthorized staff | `TestMonitorSecurity.test_plain_internal_user_is_denied_by_every_public_rpc` | `COMBINED` | PASS locally | synthetic user |
| Allow Gym cross-branch staff | `TestMonitorSecurity.test_every_public_read_rejects_other_and_allowed_but_not_current_branch` | `COMBINED` | PASS locally | synthetic branches |
| Allow Gym stale version | `TestAllowGymGrant.test_grant_rejects_stale_version_second_grant_and_normal_failure` | `KIOSK` | PASS locally | none |
| Allow Gym without branch-eligible package | `test_grant_requires_current_usable_package_for_r1_branch` | `KIOSK` | PASS locally | none |
| Allow Gym creates no domain effect | `test_grant_creates_no_attendance_or_usage_effect` | `KIOSK` | PASS locally | none |
| Full R1 -> grant -> physical rescan | `TestKioskMonitorEndToEnd.test_r1_public_allow_physical_rescan_preserves_full_audit` | `E2E` | PASS locally | synthetic scan |
| Rescan reuses original check-in | `test_successful_rescan_reuses_r1_and_consumes_only_after_gym_effect` | `KIOSK` | PASS locally | none |
| Rescan records one gym usage/log | same method | `KIOSK` | PASS locally | none |
| Rescan leaves class unattended | same method | `KIOSK` | PASS locally | none |
| Grant expires strictly after boundary | `TestAllowGymGrant.test_expiry_is_strictly_after_boundary_and_idempotent` | `KIOSK` | PASS locally | synthetic clock |
| Duplicate rescan request is idempotent | `TestAllowGymRescan.test_same_rescan_uuid_byte_identically_replays_without_duplicate_effects` | `KIOSK` | PASS locally | none |
| Concurrent rescans create one effect | `test_different_concurrent_rescan_uuids_consume_one_grant_once` | `KIOSK` | PASS locally | local PostgreSQL |
| Eligibility changed after grant | `test_rescan_revalidates_package_status_after_grant` | `KIOSK` | PASS locally | none |
| Quantity changed after grant | `test_rescan_revalidates_package_quantity_after_grant` | `KIOSK` | PASS locally | none |
| Branch changed after grant | `test_rescan_revalidates_branch_and_persists_safe_failure` | `KIOSK` | PASS locally | none |
| Grant consumed only after complete effect | `test_expected_effect_error_rolls_back_partial_effect_and_persists_retry` | `KIOSK` | PASS locally | forced failure |
| Public-boundary partial effect rollback | `TestKioskMonitorEndToEnd.test_public_rescan_rolls_back_partial_effect_without_consuming_grant` | `E2E` | PASS locally | forced failure |
| Concurrent public Allow Gym clicks | `TestPublicAllowGymConcurrency.test_two_public_allow_clicks_have_one_winner_and_one_stale_rejection` | `E2E` | PASS locally | local PostgreSQL |
| Same initial UUID retry | `TestCheckinIdempotency.test_retry_replays_one_checkin_and_one_canonical_gym_effect` | `KIOSK` | PASS locally | none |
| Same rescan UUID retry | `TestAllowGymRescan.test_same_rescan_uuid_byte_identically_replays_without_duplicate_effects` | `KIOSK` | PASS locally | none |
| UUID reused for another member | `test_request_uuid_reuse_for_another_member_is_safely_rejected` | `KIOSK` | PASS locally | none |
| UUID reused for another branch | `test_request_uuid_reuse_for_another_branch_is_safely_rejected` | `KIOSK` | PASS locally | none |
| Timeout-after-commit replay | `test_two_cursor_unique_race_replays_winner_and_keeps_cursor_usable` | `KIOSK` | PASS locally | simulated timeout/race |
| Existing anonymous QR behavior | `TestKioskPublicResponse.test_valid_anonymous_qr_route_returns_exact_private_r1_and_replays` | `KIOSK` | PASS locally | synthetic QR |
| O1 draft invoice excluded | `TestAlertO1Invoice.test_o1_returns_no_occurrence_without_eligible_invoices` | `KIOSK` | PASS locally | synthetic invoice |
| O1 cancelled invoice excluded | same method | `KIOSK` | PASS locally | synthetic invoice |
| O1 paid invoice excluded | same method | `KIOSK` | PASS locally | synthetic invoice |
| O1 partially paid included | `test_o1_counts_only_posted_positive_residual_above_currency_rounding` | `KIOSK` | PASS locally | synthetic invoice |
| O1 payment-in-progress included | same method | `KIOSK` | PASS locally | synthetic invoice |
| O1 multiple currencies use own rounding | `test_o1_uses_each_invoice_currency_rounding_without_summing_currencies` | `KIOSK` | PASS locally | synthetic currencies |
| O1 financial detail unauthorized | `TestMonitorReadModel.test_invoice_details_require_financial_capability` | `COMBINED` | PASS locally | synthetic user |
| O1 accounting ACL also required | `test_invoice_details_require_both_capability_and_accounting_acl` | `COMBINED` | PASS locally | synthetic user |
| O2 birthday today | `TestAlertO2Birthday.test_o2_matches_only_branch_business_month_and_day` | `KIOSK` | PASS locally | synthetic date |
| O2 birthday yesterday excluded | same method | `KIOSK` | PASS locally | synthetic date |
| O2 birthday tomorrow excluded | same method | `KIOSK` | PASS locally | synthetic date |
| O2 timezone midnight | `test_o2_uses_persisted_business_date_across_utc_midnight` | `KIOSK` | PASS locally | synthetic timezone |
| O2 February 29 mapping | `test_o2_maps_february_29_to_28_only_in_non_leap_years` | `KIOSK` | PASS locally | synthetic date |
| O3 quantity 74.99/below | `TestAlertO3Package.test_quantity_uses_exact_integer_boundary_and_preserves_multiple_records` | `KIOSK` | PASS locally | synthetic packages |
| O3 quantity exact 75 | same method | `KIOSK` | PASS locally | synthetic packages |
| O3 quantity above 75 | same method | `KIOSK` | PASS locally | synthetic packages |
| O3 duration exact boundary | `test_duration_uses_persisted_business_date_at_exact_boundary` | `KIOSK` | PASS locally | synthetic date |
| O3 quantity+duration combined | `test_combined_unlimited_and_missing_duration_components` | `KIOSK` | PASS locally | synthetic packages |
| O3 unlimited/missing components | same method | `KIOSK` | PASS locally | synthetic packages |
| O3 extended expiry | `test_extended_package_uses_model_owned_effective_expiry` | `KIOSK` | PASS locally | synthetic package |
| O3 inactive/invalid/suspended excluded | `test_inactive_invalid_and_suspended_fitness_packages_are_suppressed` | `KIOSK` | PASS locally | synthetic packages |
| O4 above 10 days | `TestAlertO4Locker.test_remaining_duration_uses_exact_integer_boundary_and_multiple_lockers` | `KIOSK` | PASS locally | synthetic lockers |
| O4 exact 10 days | same method | `KIOSK` | PASS locally | synthetic lockers |
| O4 below 10 days | same method | `KIOSK` | PASS locally | synthetic lockers |
| O4 expired/invalid/unassigned excluded | `test_invalid_expired_legacy_blocked_and_unassigned_lockers_are_suppressed` | `KIOSK` | PASS locally | synthetic lockers |
| O4 multiple lockers | `test_remaining_duration_uses_exact_integer_boundary_and_multiple_lockers` | `KIOSK` | PASS locally | synthetic lockers |
| O5 first use alerts | `TestAlertO5FirstPackage.test_new_package_confirm_persists_origin_and_first_o5` | `KIOSK` | PASS locally | synthetic package |
| O5 second use does not re-alert | `test_second_use_keeps_provenance_and_second_package_never_alerts` | `KIOSK` | PASS locally | synthetic package |
| O5 blocked/failed effects do not mark | `test_failed_and_blocked_effects_do_not_mark_or_alert` | `KIOSK` | PASS locally | forced failures |
| O5 concurrent first use has one winner | `test_two_confirmations_retry_40001_with_one_o5_winner` | `KIOSK` | PASS locally | local PostgreSQL |
| O5 unknown history does not alert | `test_unknown_history_records_provenance_without_o5` | `KIOSK` | PASS locally | synthetic history |
| O5 second package never alerts | `test_second_use_keeps_provenance_and_second_package_never_alerts` | `KIOSK` | PASS locally | synthetic packages |
| O6 ineligible/redeemed/expired/cancelled excluded | `TestAlertO6Referral.test_o6_excludes_redeemed_expired_cancelled_and_out_of_window_rewards` | `KIOSK` | PASS locally | synthetic rewards |
| O6 eligible unredeemed included | `test_o6_evaluates_both_voucher_models_and_preserves_several_rewards` | `KIOSK` | PASS locally | synthetic rewards |
| O6 multiple rewards retained | same method | `KIOSK` | PASS locally | synthetic rewards |
| Orange alerts persist on R1 | O1/O3/O4/O6 pre-effect tests plus E2E O2 | `COMBINED` | PASS locally | synthetic rules |
| Orange evaluator failure is isolated | `TestAlertO4Locker.test_o4_and_other_evaluators_are_failure_isolated` | `KIOSK` | PASS locally | forced evaluator error |
| Public kiosk cannot read alerts | `TestMonitorSecurity.test_plain_internal_user_has_no_checkin_or_alert_access` | `COMBINED` | PASS locally | synthetic user |
| Public response contains no PII/alerts | `TestKioskPublicResponse.test_public_success_and_failure_use_only_safe_projection` | `KIOSK` | PASS locally | schema assertion |
| Executed logs contain no sentinels | `TestKioskMonitorEndToEnd.test_executed_workflow_logs_exclude_runtime_sentinels` | `E2E` | PASS locally | application logs only |
| Bus payload has exact approved keys | `TestMemberCheckinPublisher.test_kiosk_transition_is_the_only_six_key_bus_publication` | `COMBINED` | PASS locally | none |
| Monitor branch isolation | `TestMonitorSecurity.test_every_public_read_rejects_other_and_allowed_but_not_current_branch` | `COMBINED` | PASS locally | synthetic branches |
| Financial RPC group enforcement | `TestMonitorReadModel.test_invoice_details_require_financial_capability` | `COMBINED` | PASS locally | synthetic user |
| Version conflict | `TestMonitorReadModel.test_public_allow_and_cancel_wrappers_enforce_displayed_version` | `COMBINED` | PASS locally | none |
| Monotonic sync sequence | `TestMonitorReadModel.test_sync_uses_strict_cursor_clamps_page_and_recovers_lost_event` | `COMBINED` | PASS locally | synthetic rows |
| Sync pagination | same method | `COMBINED` | PASS locally | synthetic rows |
| Duplicate/out-of-order bus event | monitor QUnit `duplicate/out-of-order` cases | Chrome 150 monitor 30/117 | PASS locally | browser mock transport |
| Lost event recovery through real sync | `TestKioskMonitorEndToEnd.test_sync_recovers_final_state_when_transition_events_are_lost` | `E2E` | PASS locally | suppressed local bus |
| No check-in/alert deletion | `test_removing_completed_booking_retains_checkin_alert_and_audit` | `E2E` | PASS locally | deleted booking provenance detached |
| Migration audits every null candidate | `TestCheckinMigration.test_rollout_audit_lists_every_resultless_candidate_before_backfill` | `/tmp/task18-review-migration-suite.log` | PASS locally | synthetic DB |
| Wrong-branch same-member effects unknown | `test_same_member_wrong_branch_effects_remain_unknown` | `/tmp/task18-review-green-migration-branch.log` | PASS locally | synthetic DB |
| Migration immediate second invocation | `test_small_batches_are_idempotent_and_do_not_publish_or_mutate_effects` | `/tmp/task18-review-migration-suite.log` | PASS locally | synthetic DB |
| Exact unfiltered queue plan | `docs/scripts/kiosk_monitor_query_plan.py` | `/tmp/task18-query-plans-exact-review-final.txt` | PASS locally | 107 small synthetic rows |
| Exact alert-filter queue plan | same script, O2 variant | same artifact | PASS locally | small synthetic rows |
| Sanitized production-like duration/plans/anomalies | guarded rollout procedure | authorized clone | **NOT RUN** | no authorized clone |
| Four state-sequence screenshots | manual R1/waiting/Orange/success sequence | rollout artifact | **NOT RUN** | external manual evidence |
| Keyboard wedge hardware | physical smoke | rollout artifact | **NOT RUN** | hardware unavailable |
| True network interruption | physical/network smoke | rollout artifact | **NOT RUN** | external environment |
