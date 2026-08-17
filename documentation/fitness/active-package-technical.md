# Fitness Package — Technical Reference

## Active Package Resolution

### `get_current_gym_package()` — `res.partner` (am_fitness)

Returns the single active fitness package for a member as of today.

```python
domain = [
    ('division', '=', 'fitness'),
    ('partner_id', '=', self.id),
    ('state', 'in', ['valid', 'extended']),
    ('extended_date', '>=', today),
    ('qty', '>', 0),
]
# ordered by extended_date ASC, returns first
```

**All four conditions must be satisfied simultaneously.** If no record matches, returns `False`. Used by the package extension logic to identify the current package to co-extend.

---

### `get_gym_package_at_date(booking_date)` — `res.partner` (am_fitness)

Returns the package that was active on a given past date. Used exclusively by the package extension flow.

```python
domain = [
    ('division', '=', 'fitness'),
    ('partner_id', '=', self.id),
    ('state', 'not in', ['new', 'cancelled']),
    ('start_date', '<=', booking_date),
    ('extended_date', '>=', booking_date),
]
# ordered by extended_date DESC, returns first
```

Accepts any state except `new` and `cancelled`, so it matches packages that are expired, extended, done, or valid — as long as their date range covers the target date.

---

### `has_valid_gym_package(booking_date, peak_periods)` — `res.partner` (am_fitness)

Used at booking time to verify the member has enough entries to book a future class. Returns `True` if `(sum of eligible package qty) - (count of existing booked/waiting_list bookings) > 0`.

Key distinctions from `get_current_gym_package`:
- Includes packages in state `new` (not yet started), since the booking may be in the future
- Checks suspension history for the target date before anything else
- When `peak_periods=True`, filters packages by `class_period_type = 'normal'`

---

## Extended Date Computation

`extended_date` is a **computed stored field** on `service.package`, overridden in `am_fitness`:

```python
# am_fitness/models/service_package.py
extended_date = expiry_date + timedelta(days=additional_days - penalty_day)
```

- `expiry_date` — set at purchase/activation from the product duration
- `additional_days` — adjusted by `extend_package()` to shift the effective end date forward
- `penalty_day` — cumulative no-show penalties for unlimited packages, updated by `update_penalty_days()`

**Do not set `extended_date` directly.** Always go through `extend_package()` or `update_penalty_days()`, which adjust `additional_days` and `penalty_day` respectively, letting the compute re-derive the date.

---

## Deduction Flow

### Attended path

```
class.booking state: booked → show_up → attended
```

At `set_attended()` (`am_fitness/models/class_booking.py:545`):

1. `_set_service_package()` — resolves and writes `service_package_id` on the booking if not already set (calls `get_single_gym_package()`)
2. `service_package_id.get_same_day_package_usage(deduction_datetime)` — finds or creates a `package.usage` record for that calendar day (in SGT, +8h offset). `qty=1` on the usage record indicates a real attendance deduction.
3. `package_usage_id.button_confirm()` — if not already confirmed, confirms the usage which calls `service_package.adjust_qty(-1)`:
   - Decrements `qty` by 1
   - If the package was in state `new`, activates it via `action_validate()`
   - Triggers revenue amortization journal entry
   - If `qty` reaches 0, transitions state to `done`

### No-show (Forfeited) path

At `set_forfeited()` (`am_fitness/models/class_booking.py:570`):

- **Entry/Unit packages** (`qty_unit in ['unit', 'entry']`): same as attended — `get_same_day_package_usage()` → `button_confirm()` → `adjust_qty(-1)`
- **Unlimited packages** (all other `qty_unit`): creates a new `package.usage` with `qty=0` and `penalty_day=1`, then calls `update_penalty_days()` on the package

`update_penalty_days()` (`am_fitness/models/service_package.py:81`):
- Sums `penalty_day` across all `used` package usages with `penalty_day > 0`
- Writes the total to `service_package.penalty_day`
- `extended_date` is recomputed automatically (it depends on `penalty_day`)

---

## Same-Day Deduction Grouping

`get_same_day_package_usage(deduction_datetime)` (`am_fitness/models/service_package.py:97`):

```python
deduction_date = (deduction_datetime + timedelta(hours=8)).date()  # SGT
domain = [
    ('package_type', '=', 'service'),
    ('service_package_id', '=', self.id),
    ('deduction_date', '=', deduction_date),
    ('state', 'in', ['used', 'draft']),
    ('qty', '=', 1),
]
```

Returns an existing record if one is found, otherwise creates a new one in draft with `qty=1`. This ensures multiple attended bookings on the same day share one usage record and produce only one deduction.

---

## Package Extension — Technical Flow

Defined in `am_fitness/models/package_extension.py`.

### State machine (fitness division)

```
new → (button_approve) → approved
approved → (button_cancel) → cancelled
rejected/cancelled → (button_reset) → new
```

### `_execute_past_period_extension(test_mode)`

Called by `button_approve` (via `_execute_extension`):

1. Computes `missed_duration = (missed_period_end - missed_period_start).days + 1`
2. Resolves `package_at_time_id = partner.get_gym_package_at_date(missed_period_start)`
3. Computes `new_extended_date = package_at_time_id.extended_date + timedelta(days=missed_duration)`
4. Resolves `current_package_id = partner.get_current_gym_package()`
5. If `test_mode=False`:
   - Calls `package_at_time_id.extend_package(new_extended_date)` (always)
   - Calls `current_package_id.extend_package(current_new_date)` if a current package exists and is different
   - Creates a `package.extension.action` record per call to `extend_package()` for audit and reversibility

### `extend_package(extended_date)` — `service.package` (am_operation)

```python
additional_days = self.additional_days + (extended_date - current_extended_date).days
self.additional_days = additional_days
```

Adjusts `additional_days` by the delta, records the old and new dates in `service.package.extension` history, and transitions state to `extended` (or `expired` if the new date is still in the past).

### Cancellation reversal

`button_cancel()` in `am_fitness/models/package_extension.py:142`:

Iterates `action_ids` filtered to `state=done, action_type=extend` and calls `extend_package(action.date1)` — restoring the package's `extended_date` back to what it was before the extension was applied. Each reversed action is then marked `cancelled`.

---

## Guards in `_execute_extension`

Before any extension is applied, the following checks run:

| Check | Error raised if |
|---|---|
| Date range validity | `missed_period_start > missed_period_end` or either is missing |
| Period is in the past | `missed_period_end >= today` |
| No gym usage during period | Any `package.usage` with `state='used'` exists for the partner in the date range |
| New date is future | `new_extended_date <= today` |
| Package found at date | No package found by `get_gym_package_at_date()` |
