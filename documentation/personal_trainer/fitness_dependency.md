# Personal Trainer Fitness Package Dependency - Technical Documentation

## Overview

This document describes how `am_personal_trainer` enforces fitness package requirements
for PT sessions.

The dependency is conditional:

- If PT product requires fitness package (`required_fitness_package=True`), member must
  have a valid fitness package.
- If not required, PT flow continues with PT package checks only.

## Configuration Source

Fitness dependency is driven by PT product template setting:

- Field: `required_fitness_package`
- Evaluated from PT package product template in booking/check-in flows.

## Core Fitness Validator

PT module reuses the shared fitness validator from `am_fitness`:

- `custom/am_fitness/models/partner.py`
- `res.partner.has_valid_gym_package(booking_date=None, peak_periods=False)`

In PT flows, it is called with:

- `peak_periods=False`

This means PT requires a valid fitness package but does not apply peak-class restriction logic.

## Enforcement Points in `am_personal_trainer`

### 1) Trainer booking create/update

File:

- `custom/am_personal_trainer/models/trainer_booking.py`

Behavior:

- During create/update validations, system checks PT package validity first.
- If PT product requires fitness, it calls:
  - `partner.has_valid_gym_package(booking_date=start_dt.date(), peak_periods=False)`
- If invalid, raises `ValidationError` and blocks booking.

### 2) Trainer package reservation booking

File:

- `custom/am_personal_trainer/models/trainer_package.py`

Behavior:

- In `button_trainer_book`, when PT product requires fitness, it calls:
  - `partner.has_valid_gym_package(booking_date=self.booking_id.datetime_start.date(), peak_periods=False)`
- If invalid, raises `UserError`.

### 3) PT slot check-in

File:

- `custom/am_personal_trainer/models/trainer_booking.py`

Behavior:

- In `action_checkin_pt_slot`, system validates fitness package again when required.
- If invalid, check-in response returns failure message and blocks fitness-dependent flow.

## Related Usage and Penalty Logic

When PT product requires fitness and check-in/no-show paths continue:

- PT package usage is created as normal PT consumption.
- Additional fitness package usage or penalty-day logic may also be applied for the
  linked member fitness package (depending on package type and flow).

## Functional Summary

For PT products with fitness dependency enabled:

1. Member must have a valid PT package.
2. Member must also have a valid fitness package.
3. Validation is enforced at booking and check-in related points.

This ensures PT sessions that require general gym eligibility cannot proceed without
an active eligible fitness package.
