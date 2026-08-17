# Amore Check-In Logic Audit

## Scope

This document describes the current Amore member check-in logic, with emphasis on the
fitness kiosk and its frontend behavior. It is an audit only; no business logic,
security rule, Python, XML, JavaScript, or SCSS behavior is changed by this document.

Primary scope:

- Member fitness kiosk QR check-in.
- Mobile QR token issue and validation path.
- Kiosk result rendering.

Related scope:

- Legacy member check-in helpers.
- Personal trainer API check-in.
- Gym entry monitor notifications.

## Main Member Kiosk Flow

### 1. Mobile App Issues A Kiosk QR Token

The mobile app can request a short-lived QR token through:

- `/amore/api/qr/generate`
- `/amore/api/kiosk/qr-token/issue`

There are two controller implementations in the current modules:

- `am_mobile_api.controllers.fitness.AmoreFitnessApiController.issue_kiosk_qr_token`
- `am_mobile_qr_kiosk.controllers.fitness.AmoreFitnessApiQrController.issue_kiosk_qr_token`

The Redis-backed implementation stores an opaque token using the `kq.` prefix. The
token payload can contain member, longitude, latitude, branch code, and expiry data.
`am_mobile_qr_kiosk.models.res_partner.kiosk_create_qr_token` controls TTL parsing,
optional expiry handling, and same-member token reuse.

### 2. Kiosk Starts QR Capture

The kiosk frontend is implemented mainly in:

- `static/src/js/fitness_kiosk_mode.js`
- `static/src/js/qr_camera_scanner.js`
- `static/src/xml/fitness_kiosk_mode.xml`
- `static/src/scss/kiosk_mode.scss`

When the kiosk action starts:

- It loads company branding.
- It starts document-level capture for physical scanner input.
- It captures scanner-keyboard input and sends the scanned token to the backend.

The production kiosk flow is intended to use a hardware QR/barcode scanner.
The old camera scanner no longer loads an external CDN library at runtime.

### 3. QR Payload Is Decrypted And Validated

When a QR payload is detected, the frontend calls:

```text
res.partner.kiosk_decrypt_qr_payload(payload)
```

The backend accepts only Redis-backed opaque tokens with the `kq.` prefix.
Legacy Fernet/v2/v3 payloads are intentionally rejected.

The backend validates:

- Payload is present and below the maximum size.
- Token can be consumed from Redis.
- Member identifier exists in the payload.
- Expiry is still valid.
- Latitude and longitude are numeric.
- Payload location is close enough to the active kiosk company location.

Important observation:

- Comments say the QR location must be within `10` meters.
- The actual QR validation threshold is currently `1000.0` meters.
- A separate legacy kiosk class path uses `MIN_DISTANCE = 10` meters.

This should be aligned so operations, code comments, and business rules all describe
the same policy.

### 4. Member Is Resolved

After successful QR decryption, the frontend calls:

```text
res.partner.action_check_in(member_number, latitude, longitude)
```

`action_check_in` normalizes encrypted tokens if needed, searches `res.partner` by
membership number, and delegates to:

```text
partner._action_check_in()
```

If no member is found, the frontend shows a check-in failed notification and restarts
QR capture.

### 5. Check-In Record Is Created

`res.partner._action_check_in()` creates a `member.checkin` record immediately with:

- Member.
- Current UTC check-in time.
- Current environment company.

It then builds a time window from the member or user timezone:

- Window start: current local time minus `TIME_BLOCK_BUFFER_MINUTES`.
- Window end: current local time plus `TIME_BLOCK_RANGE_HOURS`.

Current constants:

- `TIME_BLOCK_BUFFER_MINUTES = 15`
- `TIME_BLOCK_RANGE_HOURS = 4`

### 6. Eligible Activities Are Processed

The check-in flow searches for:

- Class bookings in `booked` state inside the window.
- Already checked-in class bookings in `show_up`, `attended`, or `forfeited` states.
- Trainer bookings in `book` state inside the window.
- Already checked-in trainer bookings in `checked_in` or `complete` states.

If eligible class bookings are found:

- Each new class booking validates the member has a gym package.
- The booking gets a service package if missing.
- The booking state changes to `show_up`.
- `member_check_in_time` is set.
- `check_in_by` is set to `Kiosk`.

If eligible trainer bookings are found:

- The member must have a valid PT package.
- If the PT product requires a fitness package, a valid gym package is also required.
- PT package usage is created or reused.
- The booking member check-in time is set.
- The booking state changes from `book` to `checked_in`.
- When the PT booking requires fitness access, the flow also ensures same-day fitness
  usage and a gym entry log are created or reused.

The final `member.checkin` record is linked back to processed classes, trainer bookings,
package usages, and gym entry log where applicable.

### 7. Gym Access Fallback

If no eligible class or trainer booking is found, the flow treats the scan as gym
access:

- It validates the member has a gym package.
- It checks whether a same-day `gym.usage` already exists.
- It creates `gym.usage` if needed.
- It always creates a `gym.entry.log`.
- If no valid gym package exists, check-in is denied with:

```text
No valid gym package available
```

### 8. Result Response Is Rendered

The backend builds a response with:

- Member name.
- Membership ID.
- Partner ID.
- Declaration flag.
- Time block start and end.
- Activity cards for class, PT, and/or gym access.

The frontend navigates to the `fitness_checkin_results` client action. The result screen
is implemented in:

- `static/src/js/fitness_checkin_results.js`
- `static/src/xml/fitness_checkin_results.xml`

It renders:

- Member avatar and membership ID.
- "Checked In" status pill.
- Timestamp based on the browser clock.
- Activity cards.
- Done button returning to kiosk mode.

## Related Flows

### Legacy `class.booking.auto_checkin_all_member_activities`

`class.booking.auto_checkin_all_member_activities(member_number, latitude, longitude)`
is another older kiosk-oriented flow.

It:

- Requires location coordinates.
- Resolves a partner by membership number.
- Uses `env.company.calculate_distance`.
- Requires distance to be within `MIN_DISTANCE = 10` meters.
- Uses `class.period.now_period()`.
- Calls the canonical `member.checkin.submit_kiosk_scan` lifecycle service.
- Builds class and trainer booking details for display.

Observation:

- This method still exists, but the active frontend calls `res.partner.action_check_in`.
- It should be treated as legacy unless another menu, wizard, or integration still calls it.

### Personal Trainer API Check-In

The PT mobile API check-in endpoint is:

```text
/amore/api/personal-training/check-in
```

It requires:

- API key authentication.
- `booking_id`.
- Either `member_id` or `membership_number`.

It validates:

- Booking exists.
- Member owns the booking.
- Booking state is `book`.

It then calls:

```text
trainer.booking.action_checkin_pt_slot()
```

This path is separate from the kiosk QR check-in flow, although both flows can touch
trainer booking state and package usage.

### Gym Entry Monitor Notifications

`gym.entry.log` is shared by kiosk and monitor behavior.

When a `gym.entry.log` is created:

- It formats the entry time in Singapore timezone.
- It resolves branch information from partner company, user company, or environment
  company.
- It sends a bus event on channel `fitness.checkin` with event name `new_checkin`.

This is how gym access check-ins can appear in real-time monitor views.

## Frontend Review

### QR Scanner Startup

Current behavior:

- The page auto-starts scanning after entering the kiosk screen.
- The scanner tries different camera constraints.
- iOS receives special tuning for FPS, focus/exposure, zoom, and environment camera
  preference.
- A double-tap gesture switches to the next camera when more than one camera exists.

Enhancement opportunity:

- Provide a visible camera state such as "Starting camera", "Camera ready", "Scan
  failed", and "Tap here if camera does not start".
- Consider adding an explicit visible camera switch affordance instead of relying only
  on double-tap.

### Hidden Status And Controls

Current behavior:

- Scanner controls and scanner status blocks exist in the XML.
- They are hidden with inline `display:none` or `display:none !important`.
- The JavaScript updates status text, but much of it is not visible to the member.

Enhancement opportunity:

- Expose a simplified member-facing status area.
- Keep staff/debug controls hidden, but show useful operational messages.

### Geolocation Fallback

Current behavior:

- If QR payload includes latitude and longitude, the frontend uses those coordinates.
- If not, it requests browser geolocation.
- If browser geolocation fails or is unsupported, it proceeds with no location.
- `_onCheckIn` can fall back to hardcoded test coordinates (`latitude = 20`,
  `longitude = 100`) when hidden latitude/longitude inputs are missing.

Enhancement opportunity:

- Do not use test coordinates in production check-in.
- If location is required, fail clearly and instruct the member or staff what to do.
- If QR coordinates are authoritative, avoid requesting browser geolocation again.

### QR Overlay Behavior

Current behavior:

- `_toggleQrBlur(enable)` currently removes `d-none` from the overlay regardless of
  whether `enable` is true or false.
- The commented logic suggests the overlay was intended to hide when scanning succeeds.

Enhancement opportunity:

- Restore explicit enable/disable behavior or rename the method to match the current
  always-show overlay behavior.

### Error Feedback And Retry

Current behavior:

- Invalid QR payloads show a notification and update status text.
- Retry restarts QR capture and document listeners.
- Member not found also re-enables decoding and restarts capture.

Enhancement opportunity:

- Prefer a full-screen, kiosk-friendly error state for common failures instead of only
  relying on Odoo notifications.
- Add clear next actions such as "Scan again" and "Please ask front desk".

### Result Screen

Current behavior:

- The result screen displays member, status, and activity cards.
- It has an auto-redirect implementation, but `autoRedirect` is currently set to
  `false`.
- The Done button uses fixed positioning.

Enhancement opportunity:

- Confirm whether auto-return should be enabled for unattended kiosk usage.
- Make the Done button responsive without hardcoded viewport positioning.
- Show "already checked in" vs "newly checked in" if operations need that distinction.

### External Runtime Dependency

Current behavior:

- Hardware scanner input has no external runtime dependency.
- The old camera scanner no longer loads `html5-qrcode` from `unpkg.com`.
- This avoids kiosk failure when internet access, CDN availability, or CSP blocks the
  external script.

## Ranked Enhancement Recommendations

### High Priority

1. Align QR location distance policy.
   - Comments say 10 meters, QR validation uses 1000 meters, and legacy kiosk distance
     uses 10 meters.
   - Decide one policy and update constants, comments, settings, and user messages.

2. Remove production fallback to test coordinates.
   - Hardcoded `20, 100` coordinates can make troubleshooting confusing and may bypass
     intended location semantics.

3. Make scanner and failure states visible.
   - Kiosk users need clear feedback when camera permissions fail, CDN loading fails,
     QR is expired, member is not found, or no package is available.

4. Bundle the QR scanner dependency locally.
   - Runtime CDN loading is fragile for branch kiosk devices.

### Medium Priority

5. Keep active and legacy check-in entry points explicit.
   - `member.checkin.process_member_checkin` has been removed. The compatibility
     wrapper is `res.partner.action_check_in`, while
     `class.booking.auto_checkin_all_member_activities` remains a canonical effect
     invoked by the kiosk orchestrator.
   - New callers must route through the kiosk scan service rather than recreating a
     member-check-in adapter.

6. Fix the `member.checkin.checkin_type` compute for multi-activity records.
   - New kiosk records can link classes/PT through many-to-many fields but still compute
     as general.

7. Fix or rename QR overlay toggling.
   - Current behavior does not match the `enable` parameter.

8. Clean up leftover test/debug code.
   - Examples include hidden test buttons, unreachable sample response after a return,
     unused variables such as `MAX_LEN` and debug search variables.

### Lower Priority

9. Improve result page responsiveness.
   - Avoid fixed viewport positioning for the Done button.
   - Confirm behavior on branch kiosk tablet size.

10. Add frontend regression scenarios.
    - QR expired.
    - Member not found.
    - No package.
    - Already checked in.
    - Multiple activities.
    - PT requiring fitness package.

## Browser/UI Validation Notes

Local Amore Odoo was reachable at:

```text
http://localhost:8049
```

Browser inspection reached the Odoo login page. Live kiosk validation was not performed
because it would require a logged-in session and browser camera/location permission.

Recommended optional manual validation:

1. Log in to Odoo on `http://localhost:8049`.
2. Open the Fitness Kiosk action.
3. Confirm the QR scanner screen renders.
4. Confirm camera permission flow is understandable.
5. Confirm scanner status or error feedback is visible.
6. Scan a valid member QR token.
7. Confirm class/PT/gym activities render correctly on the result screen.
8. Confirm Done returns to the kiosk scan screen.
9. Check browser console for frontend errors.

## Documentation Verification Checklist

- This document is documentation-only.
- No source behavior is changed.
- Existing check-in fields, config, access rights, and Python logic are untouched.
- Confirm with `git status --short` that only this markdown file changed for this task.
