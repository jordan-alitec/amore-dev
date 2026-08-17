# Package Deduction Rules

This document summarizes the current package deduction behavior for the three
main Amore package divisions: Fitness, Wellness, and Personal Training (PT).

The behavior below is based on the current code paths in:

- `custom/am_operation/models/package_usage.py`
- `custom/am_operation/models/partner.py`
- `custom/am_fitness/models/partner.py`
- `custom/am_fitness/models/service_package.py`
- `custom/am_fitness/models/class_booking.py`
- `custom/am_fitness/models/gym_usage.py`
- `custom/am_fitness_kiosk/models/res_partner.py`
- `custom/am_wellness/models/therapy_order.py`
- `custom/am_wellness/wizards/wiz_service_therapy_package_select.py`
- `custom/am_personal_trainer/models/res_partner.py`
- `custom/am_personal_trainer/models/trainer_booking.py`
- `custom/am_personal_trainer/models/trainer_package.py`

## Shared Deduction Model

All three divisions ultimately record deductions through `package.usage`.

For `service.package` deductions:

- The usage has `package_type = "service"`.
- When confirmed, `package.usage.button_confirm()` calls `_confirm_service_package()`.
- If the service package is still `new`, it is validated first.
- The usage sets `amount = -qty`.
- The service package balance is reduced through `service_package_id.adjust_qty(int(amount))`.

For `credit.package` deductions:

- The usage has `package_type = "credit"`.
- When confirmed, `package.usage.button_confirm()` calls `_confirm_credit_package()`.
- If the credit package is still `new`, it is validated first.
- If no amount was manually set, the system calculates:
  `amount = -1 * qty * package usage price`.
- The credit package balance is reduced through `credit_package_id.adjust_amount(amount)`.

Cancellation/refund behavior:

- `package.usage.button_cancel()` changes a used usage to `cancelled`.
- For service package usage, it restores the deducted quantity.
- For credit package usage, it restores the deducted amount.
- If the usage is still draft, cancellation only changes the state to `cancelled`.

## Quick Deduction Scenario Matrix

| Division | Scenario | Does it create `package.usage`? | Package affected | Deduction behavior |
|---|---|---:|---|---|
| Fitness | Class booking created as `booked` or `waiting_list` | No | Fitness service package | Package is validated only; no quantity is deducted yet. |
| Fitness | Class marked `show_up` only | No | Fitness service package | Member check-in is recorded, but deduction waits until `attended` or no-show/forfeited flow. |
| Fitness | Class marked `attended` | Yes | Fitness service package | Creates/reuses same-day usage with `qty = 1`, then confirms it and deducts 1 entry. |
| Fitness | Class marked no-show / `forfeited` for entry package | Yes | Fitness service package | Creates/reuses same-day usage with `qty = 1`, confirms it, and deducts 1 entry. |
| Fitness | Class marked no-show / `forfeited` for unlimited-style package | Yes | Fitness service package | Creates penalty usage with `qty = 0` and `penalty_day = 1`; quantity is not reduced, but penalty days affect package expiry calculations. |
| Fitness | Gym entry / kiosk fallback | Yes | Fitness service package | Creates/reuses same-day usage with `qty = 1`; avoids duplicate same-day deduction for the same package. |
| Fitness | Cancel attended class | Maybe | Fitness service package | Cancels/refunds usage only if no other attended class shares the same usage. |
| Fitness | Cancel gym usage | Yes, reversal | Fitness service package | Cancels linked usage and restores deducted quantity. |
| Wellness | Add therapy order line / select package | No | Wellness service or credit package | Creates `therapy.deduction.line` only; actual usage is not created yet. |
| Wellness | Confirm therapy order after deductor verification | Yes | Wellness service or credit package | Creates one usage per deduction line and confirms it immediately. |
| Wellness | Therapy service package deduction | Yes | Service package | Deducts service quantity using `qty`. |
| Wellness | Therapy credit package deduction | Yes | Credit package | Deducts credit amount based on activity price and package discount. |
| Wellness | Cancel therapy order | Yes, reversal | Service or credit package | Cancels linked used usages and restores quantity/credit. |
| PT | Trainer booking created / reserved | No | PT service package | Package and optional required fitness package are validated; deduction waits until check-in or no-show. |
| PT | PT member check-in | Yes | PT service package | Creates/reuses PT usage with `qty = 1`, confirms it, and deducts 1 PT entry. |
| PT | PT check-in where product requires fitness | Yes | PT service package and fitness service package | Deducts 1 PT entry and also creates/reuses same-day fitness usage with `qty = 1`. |
| PT | Employee backdoor PT check-in | Yes | PT service package and optional fitness service package | Uses the same shared PT/kiosk helper, then moves booking to `complete`. |
| PT | PT no-show / absent | Yes | PT service package | Creates PT usage if missing and deducts 1 PT entry. |
| PT | PT no-show requiring fitness for unlimited-style fitness package | Yes | PT service package and fitness service package | Deducts PT entry and may create fitness penalty usage with `qty = 0`, `penalty_day = 1`. |
| PT | PT cancellation after deduction | Yes, reversal | PT package and linked fitness usage | Cancels linked package usages and restores balances through `package.usage.button_cancel()`. |

## Fitness Division

Fitness packages are `service.package` records where `division = "fitness"`.
Fitness deduction is normally entry-based or daily-usage based.

### Fitness Package Eligibility

Fitness package selection is handled by `res.partner._get_eligible_gym_packages()`.

A package is eligible when:

- It belongs to the member.
- The product division is `fitness`.
- The package state is `new`, `valid`, or `extended`.
- The remaining quantity is greater than zero.
- The booking/check-in date is within package start and extended date.
- If a branch is provided, either no usage branches are configured or the branch is allowed.
- For peak/normal class period checks, the package must have `class_period_type = "normal"`.
- The member must not have an approved suspension covering the booking date.

The first eligible package is selected by earliest extended date, then package ID.

### Scenario F1: Fitness Class Booking Created

When a class booking is created or moved to `booked` / `waiting_list`:

1. The system checks member availability.
2. It validates that the member has a valid fitness package for the class date,
   class period, and branch.
3. It checks overlapping class bookings.
4. It checks the active booking limit.
5. It may put the booking into `waiting_list` when the class is full.

No package quantity is deducted at this stage.

Booking states before deduction:

- `booked`
- `show_up`
- `waiting_list`

### Scenario F2: Fitness Class Attended

When a class booking becomes attended:

1. The booking moves to `attended`.
2. If no service package is already assigned, the system selects the eligible
   fitness package for that class date.
3. The selected package is validated again.
4. The system calls `service_package.get_same_day_package_usage()` using the
   class start datetime.
5. If a same-day usage already exists for that package with `qty = 1` and state
   `draft` or `used`, it reuses it.
6. If no same-day usage exists, it creates a new draft `package.usage`.
7. The usage is confirmed, reducing the fitness package quantity by 1.
8. The booking stores the usage in `package_usage_id`.

Important behavior:

- Multiple attended class bookings on the same day can share one same-day
  fitness usage if they use the same package and deduction date.
- This prevents multiple same-day fitness entries from being deducted for the
  same package.

### Scenario F3: Fitness Class No Show / Forfeited

When a booked class is marked forfeited:

1. Waiting-list records are removed without deduction.
2. For booked records, the system assigns and validates a fitness package.
3. If the package quantity unit is `unit` or `entry`, it uses the same
   same-day usage flow as attended bookings and deducts 1 entry.
4. Otherwise, it creates a usage with `qty = 0` and `penalty_day = 1`.
5. The usage is confirmed.
6. The package penalty days are recalculated.
7. The booking moves to `forfeited`.

Important behavior:

- For unlimited-style packages, the package may not lose quantity, but a penalty
  day is recorded and reflected in the package penalty/expiry calculations.

### Scenario F4: Fitness Gym Entry / Kiosk Fallback

When a gym usage is created directly, or kiosk check-in falls back to gym entry:

1. The system validates that the member has a valid fitness package for today.
2. It selects a single eligible gym package.
3. It calls `service_package.get_same_day_package_usage()`.
4. If needed, it creates and confirms a usage with `qty = 1`.
5. It links the resulting usage to `gym.usage.package_usage_id`.

Important behavior:

- A member should only be deducted once per package per deduction date when the
  same-day usage already exists.
- Kiosk fallback also creates a `gym.entry.log` for monitoring/display.

### Scenario F5: Fitness Cancellation / Reset

For class bookings:

- Cancelling an attended booking checks whether other attended bookings still
  share the same usage.
- If no other attended booking uses it, the usage is cancelled and the package
  balance is restored.
- Resetting a booking also cancels the usage if no other attended booking shares
  it.

For gym usage:

- Cancelling `gym.usage` cancels its linked `package.usage`.
- The package balance is restored by `package.usage.button_cancel()`.

## Wellness Division

Wellness packages can deduct either:

- `service.package` quantity; or
- `credit.package` value.

Wellness deduction is centered on `therapy.order` and its
`therapy.deduction.line` records.

### Wellness Package Eligibility

The package/service matching logic uses member package helpers:

- `_get_package_activity("service", activity)`
- `_get_package_activity("credit", activity)`

A package is considered when:

- It belongs to the member or is shared with the member.
- It is in `new`, `valid`, or `extended` state.
- Its extended date is still valid or not set.
- Its product allows the selected `product.activity`.

For the therapy order UI, the system also estimates remaining balance:

- Service package estimate uses remaining quantity after selected deduction lines.
- Credit package estimate uses remaining credit after selected deduction lines.

### Scenario W1: Wellness Service Selected But Not Deducted Yet

When a therapy order line is added:

1. The user selects a service/activity.
2. The system shows applicable service and credit packages.
3. Selecting a package creates a `therapy.deduction.line`.
4. The deduction line links the therapy order line to either a service package or
   a credit package.

No `package.usage` is created yet at this stage.

### Scenario W2: Wellness Therapy Order Confirmed

When the therapy order is confirmed:

1. The system checks that the therapy order has a deduction date.
2. Every therapy order line must be assigned to a deduction line.
3. At least one deduction line with service/activity and quantity must exist.
4. Deductor verification is requested.
5. After deductor verification, each valid deduction line creates one
   `package.usage`.
6. The usage is confirmed immediately.
7. The therapy order line stores the usage link.
8. The therapy order moves to the deducted/confirmed flow.

For service-package wellness deduction:

- Usage type is `service`.
- Quantity is the therapy deduction quantity.
- Confirming usage reduces service package quantity.

For credit-package wellness deduction:

- Usage type is `credit`.
- Quantity is the therapy deduction quantity.
- Amount is calculated using the activity price and package discount.
- Confirming usage reduces package credit/free credit.

### Scenario W3: Wellness Credit Deduction

When a credit package is used:

1. The selected activity has a default price.
2. The member helper calculates the discounted price using the credit package
   discount.
3. `package.usage` calculates a negative amount:
   `-qty * discounted_price`.
4. `credit.package.adjust_amount()` deducts from normal credit first and free
   credit after that if required.
5. If there is unamortized amount, journal adjustment logic may be triggered by
   the credit package adjustment flow.

### Scenario W4: Wellness Therapy Order Cancelled

When a therapy order is cancelled:

1. The order state becomes `cancel`.
2. Used `package.usage` records linked to the therapy order are found.
3. Each linked used usage is cancelled.
4. The service quantity or credit amount is restored through
   `package.usage.button_cancel()`.

## PT Division

PT packages are `service.package` records where `division = "pt"`.
PT deduction is mainly tied to `trainer.booking`.

Some PT products also require a valid fitness package. That requirement is
configured on `product.template.required_fitness_package`, which defaults to
enabled.

### PT Package Eligibility

PT package selection uses `res.partner.get_single_pt_package()`.

A PT package is eligible when:

- It belongs to the member.
- It has `division = "pt"`.
- It is `new`, or it is `valid` and not expired for the booking date.

Booking validation also uses `has_valid_pt_package()`:

- It checks PT packages in `new` or `valid` state.
- It checks remaining quantity.
- It subtracts active booked reservations so future reserved PT slots still
  consume availability.

### Scenario P1: PT Booking Created / Reserved

When a trainer booking is created for a member:

1. The system validates member and trainer availability.
2. It checks the member has a valid PT package.
3. It checks that the member has enough PT entries after active reservations.
4. If the selected PT package product requires fitness, it also checks for a
   valid fitness package.
5. The booking is created in `book` state.

No `package.usage` is created at booking time.

Reservation path:

- `service.package.reservation.button_trainer_book()` can attach a PT package to
  a trainer booking and put both reservation and booking into `book`.
- It also enforces the required fitness package rule before booking.

### Scenario P2: PT Member Check-In

When a PT booking is checked in through the PT API or kiosk/shared helper:

1. The booking must be in `book` state.
2. The member and booking ownership are validated.
3. The system finds the member's PT package.
4. If the PT product requires fitness, the system validates a same-branch valid
   fitness package.
5. It creates or reuses a PT `package.usage`.
6. The PT usage is confirmed, reducing the PT service package quantity by 1.
7. The trainer booking moves to `checked_in`.

PT usage fields:

- `package_type = "service"`
- `service_package_id` points to the PT package.
- `qty = 1`
- `trainer_id` and `employee_id` point to the trainer.
- `pt_booking_id` is set where the field exists.

### Scenario P3: PT Requires Fitness Package

If `required_fitness_package` is enabled on the PT product template:

1. Booking creation requires a valid fitness package.
2. Check-in requires a valid fitness package.
3. During check-in, the system also creates/uses a same-day fitness package
   usage with `qty = 1`.
4. The fitness usage is linked to `pt_booking_id` only when created by the PT
   flow.
5. A gym entry log may be created so the kiosk result screen can show a gym
   entry activity.

Important behavior:

- If a same-day fitness usage already exists, PT check-in should not double
  deduct it.
- Existing same-day fitness usage is not claimed by PT cancellation unless it was
  created and linked for that PT booking.

### Scenario P4: Employee Backdoor PT Check-In

Employee backdoor check-in calls the shared kiosk PT processing helper:

1. A `member.checkin` record is created.
2. `_process_trainer_booking_checkin_with_gym()` handles PT package usage.
3. If the PT package requires fitness, the same helper handles fitness package
   deduction.
4. If the booking is `checked_in`, the backdoor action then moves it to
   `complete`.

This means employee backdoor check-in follows the same PT and optional fitness
deduction rules as kiosk PT check-in.

### Scenario P5: PT No Show / Absent

When a booked PT slot is marked absent/no-show:

1. The booking must still be in `book` state.
2. The session start time must have passed.
3. The booking moves to `absent`.
4. The system creates PT package usage if it does not already exist.
5. The PT package is deducted by 1.

If the PT product requires fitness:

- The system looks for a valid fitness package.
- For unlimited-style fitness packages with very high quantity (`qty > 5000`),
  it creates a penalty usage with `qty = 0` and `penalty_day = 1`.
- It then recalculates package penalty days.

### Scenario P6: PT Booking Cancelled

When a trainer booking is cancelled:

1. The booking moves to `cancelled`.
2. Any active reservation is cancelled.
3. If reservation quantity had already affected package quantity, it restores
   that quantity.
4. Used PT package usages linked to the booking are cancelled.
5. If the PT product required fitness, fitness usages linked by `pt_booking_id`
   are also cancelled.

The refund/restore is handled by `package.usage.button_cancel()`.

## Division Comparison

| Division | Main Flow | Package Model | Deduction Trigger | Deduction Unit | Usage Record |
|---|---|---|---|---|---|
| Fitness | Class / gym / kiosk check-in | `service.package` | Attended, forfeited, gym entry, kiosk fallback | Entry or penalty day | `package.usage` |
| Wellness | Therapy order | `service.package` or `credit.package` | Therapy order deductor verification | Service qty or credit amount | `package.usage` |
| PT | Trainer booking | `service.package` | PT check-in, backdoor check-in, no-show | PT entry, optional fitness entry/penalty | `package.usage` |

## Key Differences

Fitness:

- Validates package at booking/check-in time.
- Deducts mainly when attendance/no-show/gym entry happens.
- Uses same-day usage to avoid duplicate entry deduction for the same package.
- Can record penalty days for unlimited-style packages.

Wellness:

- Deduction is manual/operational through therapy order lines.
- Supports both service quantity and credit amount deductions.
- Creates usage only after confirmation and deductor verification.
- Package selection is activity-based.

PT:

- Uses PT service packages.
- Deducts on check-in or no-show, not ordinary booking creation.
- May additionally require and deduct a fitness package depending on product
  configuration.
- Backdoor check-in intentionally reuses the kiosk PT deduction helper.

## Notes And Risks

- Fitness and PT both use `service.package`, but they are separated by product
  division (`fitness` vs `pt`).
- Wellness service deductions also use `service.package`, but package selection
  is based on allowed `product.activity` mappings rather than class/gym logic.
- Same-day fitness usage reuse prevents duplicate deduction, but it also means
  multiple activities may share one package usage record.
- PT required-fitness behavior depends on `product.template.required_fitness_package`.
  The field defaults to enabled for PT products unless explicitly changed.
- Some PT flows have both reservation-style logic and package-usage logic. The
  current active check-in/cancellation paths try to refund confirmed usage
  through `package.usage.button_cancel()`.
