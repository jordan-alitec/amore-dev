# Amore Kiosk and Monitor Module Ownership Design

## Decision

The implementation is split by product responsibility:

- `am_fitness_kiosk` owns member check-in records, scan orchestration, R1, Allow Gym state transitions, Orange evaluation and persistence, package effects, request idempotency, synchronization metadata, and minimal invalidation publishing.
- `am_fitness_monitor` owns every staff-facing monitor capability: queue/detail/sync projections, acknowledgement and Allow Gym RPC entry points, branch and financial authorization, monitor capability groups, bus consumption, and the monitor UI.

`am_fitness_monitor` depends on `am_fitness_kiosk`. The kiosk addon never depends on the monitor addon.

## Interface Boundary

The kiosk model exposes private, domain-focused primitives that require an already-authorized caller, such as locked Allow Gym grant/cancel transitions and privacy-safe record serialization. They are not public monitor RPC contracts.

The monitor addon extends `member.checkin` and exposes the secured staff methods:

- `monitor_get_queue(branch_id, filters=None, limit=100)`
- `monitor_sync(branch_id, after_sequence=0, limit=200)`
- `monitor_get_detail()`
- `action_allow_gym(expected_version)`
- `action_cancel_allow_gym(expected_version)`
- `action_acknowledge_alert(alert_id)`
- `monitor_get_unpaid_invoice_details()`

Each public method performs capability and branch/company authorization in `am_fitness_monitor`, then calls the smallest kiosk-owned primitive needed for the domain transition. The kiosk route and scanner never call monitor methods.

## Data and Events

`member.checkin` and `member.checkin.alert` remain defined by `am_fitness_kiosk`, because they are created and updated by scans even when the monitor addon is absent. `version` and `sync_sequence` remain on the kiosk-owned record. Minimal bus invalidations remain published by kiosk transitions; subscription, cursor persistence, stale-event handling, and recovery polling belong to the monitor.

The monitor page-size setting and monitor capability groups belong to `am_fitness_monitor`. Kiosk grace periods, Allow Gym lifetime, and alert thresholds remain in `am_fitness_kiosk`.

## Security

Normal monitor users receive no broad create/write/unlink access to check-ins or alerts. `am_fitness_monitor` owns the monitor, Allow Gym, and financial-detail groups and enforces `res.users.company_ids`, current-company consistency, optimistic versions, and accounting access. Kiosk domain primitives defensively validate record state and version, but do not duplicate staff-role policy.

## Testing

- Kiosk tests cover record invariants, scan behavior, R1, evaluator behavior, transition atomicity, and safe primitives.
- Monitor tests cover every public staff RPC, branch isolation, capabilities, projections, acknowledgement, cursor paging, and bus recovery.
- End-to-end tests install both addons and prove the one-way interface.

## Migration From Work Already Completed

Existing public staff methods and monitor-specific groups currently implemented in `am_fitness_kiosk` are moved during the monitor security task. Their locked transition logic stays in kiosk under private method names. Existing kiosk tests are split so domain-transition tests remain in kiosk and authorization/RPC tests move to monitor.
