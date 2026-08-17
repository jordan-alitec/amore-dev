# Mobile QR Kiosk (Redis Token) - Technical Documentation

## Overview

This flow uses a short Redis-backed token for kiosk QR scanning:

1. Mobile app calls `POST /amore/api/qr/generate`
2. Backend stores compact payload in Redis
3. Backend returns short token (example: `kq.AbCdEf12345`)
4. Kiosk scans token, resolves payload from Redis, and consumes token

The payload and token strategy is designed to keep QR content short and scanning fast.

## Request Payload (Compact)

The API accepts compact keys:

```json
{
  "m": "BJ107795",
  "lo": 103.73981,
  "la": 1.334743,
  "bc": "BJ",
  "exp": 1776312345
}
```

Field meaning:

- `m`: membership id (required; also accepts `membership_id`)
- `lo`: longitude (optional; also accepts `longitude`)
- `la`: latitude (optional; also accepts `latitude`)
- `bc`: branch code (optional; also accepts `branch_code`)
- `exp`: UNIX timestamp expiry (optional)

## TTL / Expiry Behavior

- If `exp` is provided:
  - TTL is calculated as `exp - now`
  - Request is rejected if TTL is `<= 0`
  - TTL is capped to max `330` seconds in bridge implementation
- If `exp` is not provided:
  - Fallback to `am_kiosk_qr.ttl_seconds` from settings
  - Value is clamped to `[10, 600]`

## Redis Keys

### 1) Token payload key

- Format: `am_kiosk_qr:<token_id>`
- Value: JSON payload (`m`, `lo`, `la`, `bc`, `exp`)
- TTL: calculated as above

### 2) Member index key (token reuse)

- Format: `am_kiosk_qr:idx:<member_hash>`
- Value: `<token_id>`
- TTL: same as payload key

`member_hash` is derived from SHA1 of member id and truncated for short key length.

## Same-Member Token Reuse

To reduce spam and keep response stable:

1. On generation request, backend checks `am_kiosk_qr:idx:<member_hash>`
2. If index points to an existing unexpired payload key, backend returns the same token
3. If index is stale, backend removes index and creates a new token
4. New token creation stores both payload key and member index key

This keeps token string short while avoiding repeated token creation for rapid repeated requests.

## Scan/Consume Behavior

On kiosk side:

- Token with prefix `kq.` is resolved from Redis using one-time consume logic (`GETDEL` when available)
- If token is missing/expired/consumed, request fails as invalid or expired
- Compact keys are normalized internally:
  - `m -> member_id`
  - `lo -> longitude`
  - `la -> latitude`
  - `bc -> branch_code`
- Expiry validation:
  - Uses `exp` when present
  - Falls back to legacy `time_generated` validation for backward compatibility

## Backward Compatibility

Kiosk decrypt flow still supports:

- `kq.` Redis token (new)
- `v3.` compact AES token
- `v2.` compressed AES token
- legacy Fernet token

## Relevant Code Locations

- API issue endpoint:
  - `custom/am_mobile_qr_kiosk/controllers/fitness.py`
- Redis token creation + reuse:
  - `custom/am_mobile_qr_kiosk/models/res_partner.py`
- Token consume + decrypt validation:
  - `custom/am_fitness_kiosk/models/res_partner.py`
- API collection example:
  - `custom/am_mobile_api/amore-api-documentation.json`

