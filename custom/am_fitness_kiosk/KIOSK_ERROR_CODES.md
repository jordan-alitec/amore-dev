# Fitness Kiosk QR Error Codes

This document maps kiosk QR/check-in error codes to their technical causes.
User-facing scan errors should use this format:

```text
<public error message> [Code: <code>]
```

Example:

```text
QR Code is invalid or has expired. Please generate a new QR code using the mobile app. [Code: 18]
```

## Public Messages

| Codes | Public message |
|---|---|
| 1, 2, 3, 4, 6, 8, 9, 10, 11, 12, 13, 14, 16, 17 | Invalid QR Code. Please generate a valid QR code using the mobile app. |
| 5, 26, 27, 29, 30 | System error detected. Please contact the front desk for assistance. |
| 7, 18 | QR Code is invalid or has expired. Please generate a new QR code using the mobile app. |
| 15, 25, 28 | There is no valid package for entry. Please contact the front desk for assistance. |
| 19, 20, 23 | Please generate the QR code when you are near the kiosk. |
| 21, 22, 24 | Member details could not be found. Please contact the front desk for assistance. |

## Code Reference

| Code | Technical cause | Typical source |
|---|---|---|
| 1 | Payload does not look like an encrypted kiosk token. Usually an unknown QR code or unsupported barcode was scanned. | QR decrypt validation |
| 2 | Empty or invalid payload was received. | QR decrypt validation |
| 3 | QR payload exceeded the maximum allowed length. | QR decrypt validation |
| 4 | Opaque Redis token has an invalid `kq.` format. | QR token validation |
| 5 | Redis is not configured or unavailable for kiosk QR token lookup. | QR token validation |
| 6 | The kiosk could not resolve the opaque QR token. | QR token validation |
| 7 | Opaque QR token is invalid, consumed, or expired. | QR token validation |
| 8 | Redis token payload exists but contains corrupted/non-JSON data. | QR token validation |
| 9 | Reserved for legacy QR formats that are no longer accepted. | QR decrypt validation |
| 10 | Reserved for legacy QR formats that are no longer accepted. | QR decrypt validation |
| 11 | Reserved for legacy QR formats that are no longer accepted. | QR decrypt validation |
| 12 | Reserved for legacy QR formats that are no longer accepted. | QR decrypt validation |
| 13 | QR token processing RPC failed. | QR decrypt validation |
| 14 | Decrypted data is not a JSON object. | QR decrypt validation |
| 15 | QR branch code does not match the kiosk branch. | Branch/package validation |
| 16 | Decrypted payload is missing `member_id`. | QR decrypt validation |
| 17 | Decrypted payload has an invalid expiry timestamp format. | QR expiry validation |
| 18 | QR code has expired. | QR expiry validation |
| 19 | Decrypted latitude/longitude cannot be parsed. | Location validation |
| 20 | QR location is too far from the kiosk/company location. | Location validation |
| 21 | No member matched the scanned member code during member lookup. | Member lookup |
| 22 | Member validation RPC/search failed unexpectedly. | Member lookup |
| 23 | No usable location data is available before check-in. | Location validation |
| 24 | Backend check-in could not find a matching member. | Check-in validation |
| 25 | Member has no valid gym/package access for this check-in. | Package validation |
| 26 | Kiosk session is missing or does not match the public branch route. | Public kiosk session |
| 27 | Kiosk branch/company registry is invalid. | Public kiosk session |
| 28 | Member belongs to a different branch than this kiosk. | Branch/package validation |
| 29 | Generic system/check-in processing error. Check Odoo logs for traceback. | System/RPC processing |
| 30 | Hardware scanner buffer exceeded the configured maximum payload length. | Hardware scanner input |

## Implementation Notes

- The kiosk only accepts Redis-backed opaque `kq.` tokens.
- Legacy Fernet/v2/v3 QR payloads are intentionally rejected.
- The frontend mapping lives in `static/src/js/fitness_main_menu.js` and the legacy `static/src/js/fitness_kiosk_mode.js`.
- The backend still returns technical errors so support/debugging can identify the real cause.
- The kiosk UI converts technical errors into the grouped public message and appends the code.
- Keep this document updated whenever adding or changing kiosk QR/check-in errors.

## Popup Test Endpoint

Public popup test routes are blocked by default. They only work when the
`am_fitness_kiosk.enable_public_test_routes` system parameter is explicitly set
to a truthy value.

When enabled, use this endpoint to preview the public popup style without
scanning a real QR code:

```text
/amore/kiosk/<company_registry>/test-error/<code>
```

Example:

```text
http://localhost:8049/amore/kiosk/BJ/test-error/13?debug=assets
```

Invalid company registries or unsupported error codes return 404.
