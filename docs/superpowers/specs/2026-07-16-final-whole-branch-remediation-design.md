# Final Whole-Branch Remediation Design

## Goal

Close every Critical and Important whole-branch review finding plus the monitor
package-policy contract drift without changing the one-way addon dependency,
touching a non-test database, or weakening durable audit and recovery behavior.

## Architecture

`am_fitness_kiosk` remains the domain owner for anonymous scan validation,
check-in orchestration, typed terminal state, alert persistence, package
eligibility, effect idempotency, and ownership migration. `am_fitness_monitor`
remains the authorized staff projection, cursor recovery, acknowledgement, bus,
and presentation layer. No monitor code will implement package or check-in
business effects.

The implementation is boundary-first. The anonymous controller accepts only
an opaque `kq.` token, the submitted coordinates, and a canonical UUID request
identifier. It establishes an explicit public context and calls a kiosk-owned
model boundary that atomically revalidates token format, expiry, branch,
coordinates, and distance immediately before invoking `submit_kiosk_scan`.
Plain membership compatibility remains available only to authenticated
internal callers and is never reachable from the public allowlist. Anonymous
member search is removed.

## Canonical Check-In Entry Points

Every loaded kiosk, compatibility, wizard, and personal-trainer caller must end
at one of two kiosk-owned services:

1. `submit_kiosk_scan` for member-facing scans with request idempotency, R1,
   Orange alerts, package/branch selection, versioned transitions, and minimal
   invalidation publication.
2. One private typed manual-terminal service for genuinely staff-only flows.
   It creates the correctly typed record, performs the canonical effect, and
   transitions terminally in one transaction.

No caller may apply an effect while leaving a pending check-in. After all
loaded callers migrate, the direct-effect `process_member_checkin` engine and
unreachable wrappers are deleted.

## Durable Alerts and Public Projection

R1 persistence upserts one privacy-safe Red/blocking alert in the same
transaction as the blocked parent transition. Its occurrence identity makes
request replay idempotent, and it coexists with pre-effect Orange alerts.
Retention remains parent-owned and monitor projection reads the persisted
alert rather than inferring it only from `result_code`.

The required three-key public response remains `checkin_id`, `status`, and
`message`, but `checkin_id` contains `member.checkin.checkin_uuid`, never the
numeric database primary key. No response field contains member PII or internal
record IDs.

## Upgrade Ownership

A kiosk pre-migration adopts the legacy kiosk-owned Allow Gym group and XML ID
before kiosk removed-data cleanup can delete it. The monitor migration remains
idempotent and adopts either legacy or already-moved layouts. Tests construct
the exact old kiosk/old monitor layout, including direct memberships and
implied-group relations, then execute dependency-order migration twice.

## Monitor Policy, Acknowledgement, and Package Actionability

The existing seven-RPC contract carries authorized branch policy without
adding an eighth method. The initial queue projection includes normalized
`active_hours` and `page_size`; JavaScript stores the policy and uses it for
initial merge, cursor sync, client cutoff filtering, and page size. Server and
QUnit tests cover short/long windows and both page-size bounds.

Acknowledgement locks the parent, idempotently writes the alert acknowledgement,
advances the parent's sync sequence and version only when state changes, and
publishes the existing minimal six-key invalidation. A second client recovers
the acknowledgement by cursor after a missed bus event; concurrent duplicate
acknowledgements produce one logical transition.

Kiosk owns a reusable package-eligibility predicate and bounded selection
surface. Monitor uses that surface for actionability and retains its exact
priority/order contract without copying package state, date, precedence, or
branch rules. Contract tests exercise every eligibility boundary against both
the grant helper and queue ordering.

## Failure Handling

Malformed, missing, or oversized UUIDs and non-opaque member identifiers fail
before member lookup or effects. Invalid, expired, wrong-branch, or distant
tokens return the existing privacy-safe public failure shape. Integrity and
serialization races recover through the canonical request lock and replay
projection. Expected business failures transition terminally; unexpected
exceptions remain transaction-failing and do not publish partial state.

## Delivery and Verification

Implementation is split into five Lore-recorded slices:

1. Anonymous boundary and opaque public response.
2. Canonical legacy/manual callers and persisted R1 alert.
3. Ownership migration and exact old-layout upgrade regression.
4. Monitor policy, acknowledgement recovery, and package actionability reuse.
5. Version runners, evidence reports, rollout runbook, and draft PR artifact.

Each behavior begins with a focused RED test and reaches focused GREEN before
the next slice. Final evidence includes kiosk and monitor browser QUnit, full
combined, kiosk-only, fresh kiosk-only, old-layout dependency-order upgrade,
double migration/backfill, privacy/static/outdated scans, and literal queue
query plans. Sanitized production-scale database and physical hardware/network
rehearsals remain explicitly NOT RUN.
