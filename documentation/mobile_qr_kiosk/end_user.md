# Mobile QR Kiosk - End User Guide

## What this feature does

This feature lets members check in by scanning a QR code at the kiosk.

- The mobile app requests a short QR token from the server.
- The QR code contains only a short token string.
- The kiosk scans the token and validates it from server-side Redis data.

This makes QR scanning faster and more reliable.

## Normal user flow

1. Member opens mobile app and taps to generate QR.
2. App receives a short token and displays QR.
3. Member scans QR at kiosk.
4. Kiosk validates token and completes check-in.

## Important behavior

- QR token is short-lived (expires quickly).
- If member generates QR repeatedly within a short time, system may return the same active token.
- Token is one-time use when scanned by kiosk.
- If token is expired or already consumed, member must generate a new QR.

## Why member may see same QR token

This is expected for anti-spam and performance:

- If the member already has a valid unexpired token, backend returns that same token.
- This avoids creating many duplicate tokens in a short period.

## Common issues and what to do

### 1) "QR code has expired"

- Generate a new QR in mobile app and scan again immediately.

### 2) "Invalid or expired token"

- Token may have been used already or expired.
- Refresh and generate a new QR.

### 3) Scan is successful on some devices but not others

- Ensure enough screen brightness on mobile device showing QR.
- Hold device steady and center QR in kiosk camera frame.
- For iPad, use back camera where possible for better focus.

### 4) Repeated generation requests

- System may intentionally return the same active token for the same member.
- This is normal and helps prevent spam requests.

## Operational notes (for support team)

- Redis stores short-lived token records and member token index records.
- Records are auto-expired by TTL.
- Settings (Redis host/port/db/password and default TTL) are configurable in Odoo.

