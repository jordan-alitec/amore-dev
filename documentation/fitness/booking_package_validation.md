# Fitness Booking Package Validation - Technical Documentation

## Overview

This document explains how fitness booking checks whether a member has a valid package before allowing class booking.

The same core validation is reused across:

- Mobile API booking flow
- Back-office class booking flow
- Personal trainer bookings when PT products require a fitness package
- Other fitness-dependent features (for example kiosk modules)

Core validator:

- `custom/am_fitness/models/partner.py`
- Method: `res.partner.has_valid_gym_package(booking_date=None, peak_periods=False)`

## Booking Flows That Enforce Package Check

### 1) Mobile API

Endpoint logic:

- `custom/am_mobile_api/controllers/fitness.py`
- Booking handler calls:
  - `partner.has_valid_gym_package(booking_date=class_schedule.start_datetime.date(), peak_periods=(class_schedule.class_period_type == 'normal'))`
- If invalid, API returns:
  - `"No valid fitness package found"` (HTTP 400)

### 2) Back-office Booking

Model logic:

- `custom/am_fitness/models/class_schedule.py`
- `class.schedule.book_class(...)` calls:
  - `partner_id.has_valid_gym_package(booking_date=booking_date, peak_periods=is_peak_period)`
- If invalid, raises:
  - `UserError('No valid package found for this member.')`

### 3) Personal Trainer (`am_personal_trainer`)

When a PT product is configured with `required_fitness_package=True`, PT flows also enforce
fitness package eligibility via `has_valid_gym_package(...)`.

Main enforcement points:

- `custom/am_personal_trainer/models/trainer_booking.py`
  - During booking creation/update, if PT package requires fitness:
    - `partner.has_valid_gym_package(booking_date=start_dt.date(), peak_periods=False)`
  - If invalid, raises `ValidationError` and blocks PT booking.
  - During PT check-in (`action_checkin_pt_slot`), it validates again before usage creation.

- `custom/am_personal_trainer/models/trainer_package.py`
  - In `button_trainer_book`, when the selected PT package requires fitness:
    - `partner.has_valid_gym_package(booking_date=self.booking_id.datetime_start.date(), peak_periods=False)`
  - If invalid, raises `UserError`.

Notes for PT integration:

- PT fitness requirement is product-driven (`required_fitness_package` on PT product template).
- PT check always passes `peak_periods=False`, so it requires a valid fitness package
  but does not enforce peak-period-only class restriction.
- On PT check-in/no-show flows, additional package usage/penalty logic may run for the
  linked fitness package when required.

## Validation Rules in `has_valid_gym_package`

Method:

- `custom/am_fitness/models/partner.py`
- `def has_valid_gym_package(self, booking_date=None, peak_periods=False):`

Checks performed:

1. **Suspension check**
   - If member has a completed suspension record covering `booking_date`, validation fails.

2. **Fitness package domain**
   - `product_id.division = 'fitness'`
   - `state in ['new', 'valid', 'extended']`
   - `qty > 0`

3. **Peak-period restriction**
   - When `peak_periods=True` (peak class), only packages with:
     - `class_period_type = 'normal'`
   - When `peak_periods=False` (non-peak class), all fitness packages are considered.

4. **Current booking consumption**
   - Counts member's future bookings in states:
     - `['booked', 'waiting_list']`
   - Uses this count to determine whether package quantity still covers booking capacity.

5. **Available quantity decision**
   - Returns `True` only when total usable package qty exceeds current future booking count.
   - Otherwise returns `False`.

## Peak vs Non-Peak Behavior

- Peak classes are identified by:
  - `class_schedule.class_period_type == 'normal'`
- For peak classes, member must have a peak-eligible fitness package (`class_period_type='normal'`).
- Non-peak classes accept any valid fitness package.

## Related Notes

- Mobile booking also applies class/waiting-list behavior after package validation:
  - booking state is set to `booked` or `waiting_list` depending on booking and class limits.
- Package validation itself is centralized in `res.partner.has_valid_gym_package`, which keeps behavior consistent across callers.
- PT module adds conditional fitness enforcement on top of PT package rules, based on each PT product configuration.
- PT-specific details are documented in:
  - `documentation/personal_trainer/fitness_dependency.md`

## Troubleshooting

If member cannot book despite owning a package, verify:

- Package division is `fitness`
- Package state is `new`, `valid`, or `extended`
- Package `qty` is still greater than zero
- For peak classes, package `class_period_type` is `normal`
- Member has no active suspension covering the booking date
- Member does not already consume all available quantity with existing future bookings
