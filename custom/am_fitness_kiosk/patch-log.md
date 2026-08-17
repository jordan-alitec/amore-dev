# Patch Log

## 2026-07-16 - Close lifecycle and ownership review gaps

Datetime: 2026-07-16 10:11:17 +08

- Restricted the anonymous scan boundary to the opaque public response and
  routed loaded compatibility, wizard, and PT callers through the durable
  `member.checkin` lifecycle.
- Kept R1 denial durable, effect-free, and recoverable only through audited
  Allow Gym plus a physical rescan.
- Adopted legacy Allow Gym group ownership before obsolete kiosk security data
  cleanup and paired the upgrade with the idempotent historical backfill.
- Made kiosk the reusable owner of branch-aware gym package eligibility used by
  monitor queue prioritization.
- Denied forged generic-RPC scan callers and forged lifecycle-write context,
  using an in-process token for state-machine mutations.
- Scoped invoice/locker alerts to the check-in company/branch and applied the
  configured package/locker percentage thresholds at exact boundaries.
- Rejected unsafe timing settings and foreign-branch packages in O3 alerts.
- Denied monitor bus-channel subscriptions by default so only the dependent
  monitor capability layer can authorize a branch.
- Bumped the module version from `16.0.0.0.0.17` to `16.0.0.0.0.18`.

Files touched:
- `__manifest__.py`
- `controllers/`
- `migrations/16.0.0.0.0.18/`
- `models/`
- `CHECK_IN_LOGIC_AUDIT.md`
- `tests/`
- `wizards/`

## 2026-07-07 - Keep kiosk QR tokens valid until expiry

Datetime: 2026-07-07 11:11:11 +08

- Changed kiosk QR validation to read Redis-backed `kq.` token payloads without deleting them on first successful scan.
- Kept the existing Redis TTL expiry behavior so tokens remain valid until their configured timeout.
- Updated kiosk frontend comments to reflect validation-only handling instead of one-time token consumption.
- Bumped the module version from `16.0.0.0.0.7` to `16.0.0.0.0.8`.

Files touched:
- `__manifest__.py`
- `models/res_partner.py`
- `static/src/js/fitness_kiosk_mode.js`
- `static/src/js/qr_scanner_utils.js`

## 2026-05-21 - Harden public kiosk token scanning

Datetime: 2026-05-21 12:07:08 +08

- Restricted kiosk QR validation to Redis-backed opaque `kq.` tokens only and removed legacy Fernet/v2/v3 decryption code paths.
- Removed raw QR payload logging exposure, hardcoded debug booking lookup, and unreachable sample check-in response code.
- Set the activity check-in grace buffer to 15 minutes and aligned gym duplicate checks to the Singapore local day.
- Blocked public kiosk test routes by default and removed the legacy authenticated `/amore/kiosk` backend redirect.
- Kept hardware scanner input as the supported scan path and removed the external camera scanner CDN dependency.
- Updated kiosk audit and error-code documentation to match the hardened token flow.

Files touched:
- `__manifest__.py`
- `controllers/main.py`
- `models/res_partner.py`
- `static/src/js/fitness_main_menu.js`
- `static/src/js/fitness_kiosk_mode.js`
- `static/src/js/qr_camera_scanner.js`
- `static/src/js/qr_scanner_utils.js`
- `CHECK_IN_LOGIC_AUDIT.md`
- `KIOSK_ERROR_CODES.md`

## 2026-05-19 - Reuse class show-up attendance flow

- Updated kiosk class booking check-in to call the shared class-booking show-up helper.
- Completed class schedules now inherit the same immediate attended-and-deduct behavior as staff show-up.

Files touched:
- `__manifest__.py`
- `models/res_partner.py`

Remaining risks:
- Physical kiosk check-in should still be smoke-tested on device for scanner/session behavior.

## 2026-05-12 - Retitle kiosk fallback guidance

- Replaced kiosk-facing fallback wording that told users to contact the system administrator with front desk guidance.
- Kept the existing QR/package/member error mapping unchanged.

Files touched:
- `controllers/main.py`
- `static/src/js/fitness_kiosk_mode.js`
- `static/src/js/fitness_main_menu.js`
- `KIOSK_ERROR_CODES.md`
- `__manifest__.py`

Remaining risks:
- Any future kiosk error-code additions should keep the public wording aligned across the controller, JS, and reference document.

## 2026-05-10 - Public fitness kiosk scan flow

- Added a company-specific public kiosk entry point at `/amore/kiosk/<company_registry>` so kiosk check-in can run without reusing backend user sessions.
- Added a public kiosk bootstrap page, allowlisted kiosk RPC bridge, company-scoped validation, and test-only routes for sample result and error popup previews.
- Refined the kiosk main menu and result screens for iPad kiosk use, including company-logo rendering, scanner instructions, sample profile image support, and activity card layout.
- Added keyboard-wedge barcode scanner handling alongside the existing camera QR flow, with shared token processing and retry behavior.
- Added kiosk scan error grouping documentation and popup-style user feedback for mapped QR/package/member/system errors.
- Removed the legacy `FitnessKioskMode` XML asset wiring from the public kiosk flow while keeping the remaining backend action pointed at the current main menu.

Files touched:
- `__manifest__.py`
- `controllers/main.py`
- `models/__init__.py`
- `models/res_partner.py`
- `models/gym_entry_log.py`
- `views/fitness_kiosk_views.xml`
- `views/public_kiosk_templates.xml`
- `static/src/js/*.js`
- `static/src/xml/*.xml`
- `static/src/scss/kiosk_mode.scss`
- `static/src/img/*`
- `CHECK_IN_LOGIC_AUDIT.md`
- `KIOSK_ERROR_CODES.md`

Remaining risks:
- Physical iPad camera permission behavior and hardware barcode scanner timing still need live device validation.
- Public kiosk RPC access relies on the current allowlist and company checks; future kiosk methods should be added narrowly and reviewed for cross-company leakage.

## 2026-06-29 - Show kiosk verification overlay while processing scans

Datetime: 2026-06-29 12:47:11 +08

- Added a full-screen `VERIFYING` overlay while kiosk scan/check-in RPC calls are processing.
- Hid the overlay on success, mapped kiosk errors, and request failures so the scanner can continue retrying.
- Added a static test that verifies the overlay template, styles, and JavaScript hooks are wired.
- Bumped the module version from `16.0.0.0.0.5` to `16.0.0.0.0.6`.

Files touched:
- `static/src/js/fitness_main_menu.js`
- `static/src/scss/kiosk_mode.scss`
- `static/src/xml/fitness_main_menu.xml`
- `tests/test_verifying_overlay_static.py`
- `__manifest__.py`

## 2026-07-01 - Fix kiosk Sass asset compilation

Datetime: 2026-07-01 07:12:36 +08

- Changed mixed-unit CSS `min()` calls to `Min()` so Sass does not evaluate them as math.
- Preserved the browser-side CSS behavior for kiosk verification and QR window sizing.
- Bumped the module version from `16.0.0.0.0.6` to `16.0.0.0.0.7`.

Files touched:
- `__manifest__.py`
- `static/src/scss/kiosk_mode.scss`

## 2026-07-15 - Record authoritative first package use

Datetime: 2026-07-15 22:55:32 +08

- Added a migration-safe, row-locked first-use marker to service packages.
- Persisted the originating kiosk check-in on confirmed package usage and
  emitted O5 only for the winning use of the first qualifying package.
- Treated ordinary kiosk class show-up as successful attendance through the
  shared marker without creating a synthetic package deduction.
- Bumped the module version from `16.0.0.0.0.9` to `16.0.0.0.0.10`.

Files touched:
- `__manifest__.py`
- `models/__init__.py`
- `models/checkin_alert_service.py`
- `models/package_usage.py`
- `models/res_partner.py`
- `models/service_package.py`
- `tests/__init__.py`
- `tests/test_alert_o5_first_package.py`

## 2026-07-15 - Keep reused usage origin current

Datetime: 2026-07-15 23:05:57 +08

- Made a validated current kiosk context override stale origin on a reused
  draft package usage, while clearing mismatched explicit origins.
- Added marker-only two-cursor contention coverage independent of package
  quantity and package-usage state writes.
- Bumped the module version from `16.0.0.0.0.10` to `16.0.0.0.0.11`.

Files touched:
- `__manifest__.py`
- `models/package_usage.py`
- `tests/test_alert_o5_first_package.py`

## 2026-07-15 - Restrict kiosk to domain primitives

Datetime: 2026-07-15 23:18:48 +08

- Moved staff authorization and public monitor RPC ownership out of kiosk.
- Kept private locked Allow Gym transitions and six-key invalidations.
- Removed broad internal-user check-in access and monitor-only settings.
- Made accounting and raw-company concurrency fixtures install-order safe.
- Bumped the module version from `16.0.0.0.0.11` to `16.0.0.0.0.12`.

Files touched:
- `__manifest__.py`
- `models/checkin_alert_service.py`
- `models/member_checkin.py`
- `models/res_company.py`
- `security/ir.model.access.csv`
- `security/kiosk_monitor_security.xml`
- `tests/`
- `views/res_company_views.xml`

## 2026-07-15 - Close the remaining class check-in bus path

Datetime: 2026-07-15 23:36:00 +08

- Removed the class-booking `process_checkin()` publisher that exposed member,
  class, time, and branch display data on the global bus channel.
- Kept the branch-scoped six-key `member.checkin` invalidation as the sole
  monitor publication boundary.
- Bumped the module version from `16.0.0.0.0.12` to `16.0.0.0.0.13`.

Files touched:
- `__manifest__.py`
- `models/fitness_kiosk.py`
## 2026-07-16 - Harden kiosk rollout audit and application logs

Datetime: 2026-07-16 01:40:08 +08

- Added a pre-migration audit regression for every result-less check-in
  candidate and its ambiguity evidence.
- Removed member, booking, check-in, request, and raw exception data from
  application-owned kiosk log messages.
- Bumped the module version from `16.0.0.0.0.14` to `16.0.0.0.0.15`.

Why it changed:
- Rollout must expose ambiguous migration candidates before mutation and keep
  operational logs privacy-safe.

Files touched:
- `__manifest__.py`
- `controllers/main.py`
- `migrations/16.0.0.0.0.15/post-migrate.py`
- `models/checkin_alert_service.py`
- `models/fitness_kiosk.py`
- `models/res_partner.py`
- `models/service_package.py`
- `tests/test_checkin_migration.py`
- `wizards/wiz_member_checkin.py`
## 2026-07-16 - Enforce branch-safe migration and legacy fallbacks

Datetime: 2026-07-16 01:58:15 +08

- Required exact member and branch consistency for direct and package-linked
  class, gym, PT, and wellness migration evidence.
- Returned stable generic compatibility responses from all four legacy kiosk
  exception paths.
- Added focused migration, fallback, and repeatability regressions.
- Bumped the module version from `16.0.0.0.0.15` to `16.0.0.0.0.16` with an
  idempotent versioned migration runner.

Why it changed:
- Wrong-branch history must never become `LEGACY_SUCCESS`, and original
  failures must not be masked by logging-cleanup `NameError`s.

Files touched:
- `__manifest__.py`
- `hooks.py`
- `migrations/16.0.0.0.0.16/post-migrate.py`
- `models/fitness_kiosk.py`
- `tests/__init__.py`
- `tests/test_checkin_migration.py`
- `tests/test_legacy_kiosk_failure_paths.py`

## 2026-07-16 - Keep package provenance branch-exact

Datetime: 2026-07-16 02:16:04 +08

- Required stored package-usage check-ins to match every concrete PT,
  wellness, class, or gym origin branch.
- Required exact class-attendance fallback check-ins to match the booking
  branch while preserving reliable used/type/time classification.
- Added cross-branch and same-branch package-backfill regressions.
- Bumped the module version from `16.0.0.0.0.16` to `16.0.0.0.0.17` with an
  idempotent versioned migration runner.

Why it changed:
- A same-member check-in from another branch is not durable provenance for a
  package effect performed at the owning branch.

Files touched:
- `__manifest__.py`
- `hooks.py`
- `migrations/16.0.0.0.0.17/post-migrate.py`
- `tests/test_checkin_migration.py`
