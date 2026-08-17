# Amore Odoo Test Plan

## 1. Overview
- Project: `amore`
- Odoo version: `16`
- Scope: `repo/amore/custom`, `repo/amore/oca`, `repo/amore/others`
- Modules reviewed: 49 custom modules under `repo/amore/custom`
- Note: `repo/amore/others` does not exist in this checkout; OCA modules are read-only support dependencies
- Assumption note: a few low-signal modules were inferred from filenames and manifests only

## 2. Module Summary

| Module | Purpose | Main models | Main views/menus | Main workflows |
|---|---|---|---|---|
| `ac_action_server_extended` | Extend server actions with extra fields and UI | `ir.actions.server` | Server action form extension | Configure enhanced server actions | Low |
| `am_access_matrix` | Empty placeholder module in this checkout | None found | None | None | N/A |
| `am_account_webservice` | Assumption: create daily invoices from external accounting data/feed | `account.move` | Minimal/no UI | Build invoice payload from branch/account lines and create outbound invoice | High |/Users/jordan/Alitec/docker/odoo16/repo/amore/testing/system-testing.md
| `am_auth_ip` | Map users to allowed IPs for login/API access | `auth.ip.mapping`, `res.users` | IP mapping form | Maintain IP whitelist per user | High |
| `am_business_report` | Dashboards and business reports for sales, attendance, closing, and instructor fee | `daily.sales.report`, `business.report.class.attendance`, `business.report.instructor.attendance`, `daily.closing.*`, `am.instructor.fee.report`, `business.report.sales.ranking` | Dashboard, closing report, ranking, fee report, settings | Daily closing, ranking, attendance analytics, cron-driven reports | High |
| `am_combined_booking_view` | Combined booking view for wellness/fitness/PT | `combined.booking.view`, `res.partner` | Combined booking tree/form | Unified member booking lookup | Medium |
| `am_corporate_sale` | Corporate sale conversion flow | `corporate.sale`, `credit.package`, `service.package` | Corporate sale menu/form, wizard | Convert corporate sales into member packages | High |
| `am_customer_portal` | Portal pages for self-service booking and order details | Portal controllers over `service.booking`, `class.booking`, `therapy.order` | Portal pages | View own bookings and therapy details | Medium-High |
| `am_customer_voice` | Customer feedback/voice ticketing | `am.customer.voice`, `voice.subject` | Voice ticket form/tree | Log and manage customer feedback | Medium |
| `am_demo_data` | Demo product/activity seed data | None | None | Load demo CSV data | Low |
| `am_fitness` | Core fitness domain: class schedules, bookings, attendance, package extension, gym usage, locker touchpoints | `class.schedule`, `class.booking`, `fitness.class`, `fitness.instructor.attendance`, `package.extension`, `package.usage`, `gym.usage`, `gym.entry.log`, `branch.studio` | Class booking/calendar, schedule, package extension, member, locker, settings, wizards | Book/cancel classes, select spots, extend packages, authenticate staff, record attendance, cron updates | Very High |
| `am_fitness_kiosk` | Web kiosk for member check-in | `fitness.kiosk`, `member.checkin`, `class.period` | Kiosk screen, member check-in, partner/company settings | Scan/check-in members and manage kiosk flow | High |
| `am_fitness_monitor` | Monitoring UI for class bookings/check-in via bus wrapper | `class.booking`, `fitness.bus.wrapper`, `service.package` | Monitor screen | Live monitoring of bookings and check-in status | Medium |
| `am_gift_voucher` | Gift voucher issuance and package linkage | `amore.voucher`, `credit.package`, `service.package` | Voucher form, create gift wizard | Create/redeem gift vouchers | Medium-High |
| `am_locker` | Locker rental, transfer, renewal, member locker management | `branch.locker`, `locker.branch.config`, `res.partner`, `sale.order` | Locker forms, settings, member views | Rent, renew, transfer, update lockers | High |
| `am_login_branch_selection` | Branch selection during login/website flow | `ir.http` | Login template | Choose branch context at login | Medium |
| `am_loyalty` | Loyalty ledger, redemption, expiry, and sale/payment integration | `amore.loyalty`, `sale.line.loyalty`, `loyalty.transaction`, `loyalty.expiry.report` | Loyalty, partner, product, sale, payment, expiry report | Accrue, redeem, reserve, expire loyalty points | High |
| `am_master` | Core master data for members, branches, staff, products, holidays, sequences, booking limits | `res.partner`, `branch.locker`, `hr.employee`, `hr.job`, `member.segment`, `public.holiday`, `product.*` | Core master menus/forms/settings | Maintain reference data, member NRIC, booking limits, cron-driven updates | High |
| `am_mobile_api` | Main mobile/web API for members, bookings, sales, loyalty, PT, wellness, leads, QR | `api.key`, `api.request.log`, `res.users`, `res.partner` | API key/log views, settings, users | Authenticate, log requests, serve booking and sales endpoints | Very High |
| `am_mobile_apps` | Mobile app catalog sync configuration | `res.config.settings`, `catalog.sync`-style hooks on products/bookings | Settings | Push catalog updates to app backend | Medium-High |
| `am_mobile_member_declaration` | Mobile declaration field/config support | `res.config.settings`, `res.partner` | Partner/settings forms | Capture declaration-related partner data | Medium |
| `am_mobile_notification` | Notification templates and queue with cron | `am.mobile.notification.config`, `am.mobile.notification.queue`, `am.mobile.notification.template` | Notification configs/queue/templates | Enqueue and send notifications for schedules/extensions | High |
| `am_mobile_qr_kiosk` | QR token bridge for kiosk/mobile app | `res.config.settings`, `res.partner` | Settings | Issue QR token via mobile API bridge | High |
| `am_odoo_accounting_integration` | Assumption: push daily invoice summary to a remote Odoo instance via XML-RPC | `account.move`, `res.company` | Minimal/no UI | Aggregate posted invoices by category and remote-call another DB | Very High |
| `am_operation` | Core service booking, package usage, package extension, and POS-like sale operations | `service.booking`, `package.extension`, `package.usage`, `credit.package`, `service.package`, `sale.order`, `combo.package` | Booking, service package, package extension, calendar, product, config, wizards | Book services, approve/reject extensions, create packages, allocate tender, cancel flows | Very High |
| `am_operation_session` | Sale session locking and journal/period control | `amore.sale.session`, `period.lock`, `account.move`, `account.payment` | Period lock, session, payment views | Open/close sessions, lock periods, change journals, manage free items | High |
| `am_package_conversion` | Convert member packages between package types | `package.conversion`, `package.conversion.simulator`, `credit.package`, `service.package` | Conversion, simulator, config, package forms | Select member package, simulate, apply conversion | High |
| `am_package_conversion_payment` | Bring package conversion into payment flow | `sale.order`, `wiz.sale.payment` | Payment wizard extension | Include conversion as payment voucher during sale payment | High |
| `am_package_migration` | Migration helper for package models | `credit.package`, `service.package` | Package forms | Data migration support | Medium |
| `am_partner_summary` | Partner summary/report wizard | `res.partner`, `sale.*` | Sale summary wizard | Summarize member sales/therapy activity | Medium |
| `am_partner_ui` | Better partner create/update/note workflows | `res.partner`, partner wizards | Partner and booking/therapy views | Create/update partner, update notes, partner UI shortcuts | Medium-High |
| `am_personal_trainer` | PT booking, trainer packages, attendance, and schedule UI | `trainer.booking`, `trainer.package`, `service.package.reservation`, `product.activity`, `res.partner` | Trainer booking, trainer package, trainer menu, calendar | Book/edit/cancel PT sessions, attendance registration, timeslot management | High |
| `am_pos_terminal` | POS terminal context and user-terminal binding | `am.pos.terminal`, `res.users`, `ir.http` | POS terminal settings, systray, user views | Enforce terminal visibility and current-terminal context | High |
| `am_sale_cancel` | Cancel sale order via confirmation wizard | `sale.order` | Sale cancel wizard | Cancel order with confirmation | Medium |
| `am_sale_commission` | Commission calculation, targets, staff allocations, and XLSX export | `commission.config`, `commission.report`, `employee.commission`, `staff.commission.line`, `branch.target`, `employee.target` | Commission config, report, target, calculation views, export | Compute consultant/therapist commissions, lock month, export report | Very High |
| `am_sale_commission_payment` | Commission-aware sale payment/invoice flow | `sale.order`, `sale.order.line`, `account.move`, `wiz.sale.payment`, `wiz.invoice.payment` | Sale/payment views | Prevent missing commission data, protect deposit lines, adjust commissionable amount | Very High |
| `am_sale_commission_payroll` | Payroll integration for commission values | `hr.payslip` | Payroll hook | Push commission into payslip/payroll logic | High |
| `am_sale_discount` | Sale discount, category/item/order discount, FOC, birthday logic | `discount.rule`, `sale.order`, `sale.order.line`, `product.foc.rule`, `sale.birthday` | Discount rules, sale views, discount wizards | Apply item/category/order discounts and FOC items | High |
| `am_sale_discount_package_conversion` | Tie discounts with package conversion flows | `sale.order` | No major UI | Ensure discount logic cooperates with package conversion | High |
| `am_sale_payment` | Main payment/invoice/deposit/installment module | `sale.order`, `sale.order.line`, `account.move`, `account.payment`, `amore.customer.deposit`, `in.house.plan`, `journal.payment.category` | Sale order, invoice, payment, deposit, journals, settings, wizards | Pay sales, apply deposits, create invoices, multi-payment, installments, cancel payments | Very High |
| `am_sale_product` | Sale-delivery mail template and stock picking behavior | `stock.picking`, `res.company`, `res.config.settings` | Stock settings | Delivery notifications | Low-Medium |
| `am_sale_referral` | Referral vouchers, member gifts, referral rule engine | `referral.rule`, `referral.voucher`, `referral.member.voucher`, `sale.order`, `res.partner` | Referral, partner, sale, menu views, wizards | Create/refund referral vouchers, redeem gifts | High |
| `am_sale_ui` | Sale UI/terminal helpers and session closing | `sale.order`, `sale.order.line`, `branch.locker`, `res.partner` | Sale order UI, POS panel widget, session closing | Front-desk sale workflow, locker visibility, commission lock support | High |
| `am_stock_request` | Internal stock request/send process | `stock.request`, `stock.send`, request/send lines, `stock.picking` | Stock request, stock send, settings, menu | Request stock, approve, send, track sequences | High |
| `am_view_access` | Capability matrix and menu/role wiring | No business models; security wiring only | Menu and access XML | Map branch manager/sales/fitness/wellness capabilities to features | High |
| `am_wellness` | Core wellness booking/therapy orders, package deduction, receipts, and reports | `therapy.order`, `therapy.order.line`, `therapy.deduction.line`, `service.booking`, `wellness.in.form`, `wellness.equipment`, `package.usage`, `res.partner`, `sale.order` | Therapy orders, service booking, package usage, menus, wizards, print/report actions | Book/edit/check-in therapy, deduce packages, update consultants, confirm forms, print receipt | Very High |
| `am_wellness_discount` | Wellness-specific discounts and anniversary usage | `therapy.order`, `credit.package`, `package.usage`, `product.activity`, `year.benefit.category` | Therapy/order, package usage, category views, wizard | Apply wellness discount rules and anniversary package usage | High |
| `amore_print` | PDF invoice/sale receipt printing and mail template | Reporting/wizard glue only | Report templates and sale payment wizard | Print invoice/receipt PDFs and email receipts | Medium |
| `chatter_logs_exact_datetime` | Front-end chatter timestamp precision enhancement | Front-end assets only | Chatter UI asset | Show exact datetime in chatter logs | Low |

## 3. End-to-End Test Scenarios

- [] `MBR-01` Member registration and profile maintenance
  - Preconditions: Member user or staff user exists; master data ready
  - Steps: Create a new member, complete required profile fields, update NRIC/mobile/birthdate, save
  - Expected result: Member record is created/updated, portal/profile fields persist, access rules are respected
  - Related modules: `am_master`, `am_partner_ui`, `am_mobile_api`
  - Priority: High
- [ ] `SEC-01` Login branch/IP restriction
  - Preconditions: User has branch/IP mapping or allowed terminal/branch
  - Steps: Log in from allowed IP/branch and from blocked IP/branch
  - Expected result: Allowed login succeeds; blocked login is denied with clear message
  - Related modules: `am_auth_ip`, `am_login_branch_selection`, `am_view_access`
  - Priority: High

### Manual booking through Odoo
- [ ] `FIT-MAN-01` Create a fitness booking manually in Odoo
  - Preconditions: Class schedule exists with available spots; member has valid package; staff user has booking rights
  - Steps: Open the fitness booking/calendar screen in Odoo, create a booking directly, select a spot, save and confirm
  - Expected result: Booking is created from the backend UI, spot is reserved, package usage updates correctly, no overbooking occurs
  - Related modules: `am_fitness`, `am_operation`, `am_view_access`
  - Priority: High
- [ ] `WEL-MAN-01` Create a wellness booking manually in Odoo
  - Preconditions: Therapist/service availability exists; member has valid service or credit package; staff user has wellness rights
  - Steps: Open the therapy/service booking form in Odoo, create the booking directly, select service/package deduction, confirm
  - Expected result: Therapy booking is created from the backend UI, deduction lines are generated, receipt/report data is available
  - Related modules: `am_wellness`, `am_operation`, `am_partner_ui`
  - Priority: High
- [ ] `PT-MAN-01` Create a personal trainer booking manually in Odoo
  - Preconditions: Trainer timeslot exists; member is eligible; staff user has PT rights
  - Steps: Open the trainer booking screen in Odoo, create/edit/cancel the session manually, register attendance if applicable
  - Expected result: PT booking lifecycle works from the backend UI and respects availability
  - Related modules: `am_personal_trainer`, `am_view_access`
  - Priority: High

### Mobile / API booking
- [ ] `FIT-MOB-01` Book a fitness class from the mobile/API flow
  - Preconditions: API auth set up; class data and package eligibility exist
  - Steps: Request available spots through the API, book the class, select a spot, cancel if needed
  - Expected result: API booking respects capacity and state transitions
  - Related modules: `am_mobile_api`, `am_mobile_qr_kiosk`, `am_fitness`
  - Priority: High
- [ ] `WEL-MOB-01` Book a wellness service from the mobile/API flow
  - Preconditions: API auth set up; wellness service and therapist availability exist
  - Steps: Fetch therapist/service availability, create booking through the API, cancel if needed
  - Expected result: API creates/cancels therapy orders and returns stable error responses
  - Related modules: `am_mobile_api`, `am_wellness`
  - Priority: High
- [ ] `PT-MOB-01` Book a PT session from the mobile/API flow
  - Preconditions: API auth set up; trainer schedules exist
  - Steps: Fetch available slots, book, edit, cancel, and list member bookings through the API
  - Expected result: PT API respects availability and booking ownership
  - Related modules: `am_mobile_api`, `am_personal_trainer`
  - Priority: High

### Other end-to-end checks
- [ ] `PKG-01` Purchase service package
  - Preconditions: Active member, valid service package, sale config set
  - Steps: Create sale order, confirm, pay
  - Expected result: Service package is created, linked to sale line, state/date fields correct
  - Related modules: `am_operation`, `am_sale_payment`, `am_master`
  - Priority: High
- [ ] `PKG-02` Purchase credit/combo package
  - Preconditions: Valid credit/combo product setup
  - Steps: Create sale order with credit/combo item, confirm, pay
  - Expected result: Correct package record created and count summaries update
  - Related modules: `am_operation`, `am_package_conversion`, `am_sale_payment`
  - Priority: High
- [ ] `PKG-03` Package conversion flow
  - Preconditions: Member has eligible source package and target package
  - Steps: Open conversion simulator, select package, apply conversion, pay if required
  - Expected result: Conversion is validated, amounts/tendered values update, package state changes correctly
  - Related modules: `am_package_conversion`, `am_package_conversion_payment`, `am_sale_payment`
  - Priority: High
- [ ] `PKG-04` Package extension approval/rejection
  - Preconditions: Package extension request exists
  - Steps: Approve extension, reject another request with standard reason, reject with custom reason
  - Expected result: Approved request updates state/date/user; reject writes note and blocks invalid rejection reason
  - Related modules: `am_operation`, `am_fitness`, `am_wellness`
  - Priority: High
- [ ] `FIT-03` Instructor attendance and fee reporting
  - Preconditions: Instructor and class schedule configured
  - Steps: Register attendance, run report/cron
  - Expected result: Attendance lines and fee report are computed; cron jobs do not double count
  - Related modules: `am_fitness`, `am_business_report`
  - Priority: High
- [ ] `WEL-02` Wellness booking edit and consultant update
  - Preconditions: Existing therapy/service booking
  - Steps: Edit booking note/time/consultant, save
  - Expected result: Audit trail preserved; only allowed roles can edit
  - Related modules: `am_wellness`, `am_partner_ui`
  - Priority: High
- [ ] `SALE-01` Sale payment with discount, referral, loyalty, and deposit
  - Preconditions: Member has deposit/loyalty/referral and discount rules configured
  - Steps: Create sale order, apply discount, apply loyalty, apply deposit, confirm payment
  - Expected result: Total changes reconcile correctly; vouchers/loyalty/deposit reduce payable amount once only
  - Related modules: `am_sale_payment`, `am_sale_discount`, `am_loyalty`, `am_sale_referral`, `am_package_conversion_payment`
  - Priority: High
- [ ] `SALE-02` Invoice payment with multiple payments
  - Preconditions: Customer invoice posted and partially paid
  - Steps: Open multi-payment wizard, pay with multiple methods, reconcile
  - Expected result: Invoice payment state becomes paid/partial as expected; reconciliations succeed
  - Related modules: `am_sale_payment`, `amore_print`
  - Priority: High
- [ ] `SALE-03` In-house payment plan with installment invoices
  - Preconditions: In-house plan configured on company/order
  - Steps: Choose in-house payment, generate invoices, post invoices
  - Expected result: Multiple invoices generated with correct dates and values; voucher logic included
  - Related modules: `am_sale_payment`
  - Priority: High
- [ ] `SALE-04` Cancel payment and refund guardrails
  - Preconditions: Posted invoice with reconciled payments exists
  - Steps: Cancel payments as non-admin and as admin
  - Expected result: Non-admin blocked from drafting payments; cancellations remove reconciliations and respect commission safeguards
  - Related modules: `am_sale_payment`, `am_sale_commission_payment`, `am_operation_session`
  - Priority: High
- [ ] `COMM-01` Commission calculation and month lock
  - Preconditions: Branch targets, employee targets, and sale lines exist
  - Steps: Compute commission report, export XLSX, lock commission month
  - Expected result: Commission amount and detail JSON are correct; XLSX export downloads; lock prevents edits
  - Related modules: `am_sale_commission`, `am_sale_commission_payment`, `am_sale_commission_payroll`
  - Priority: High
- [ ] `LOCK-01` Locker rental, renewal, and transfer
  - Preconditions: Locker branch config and member locker exist
  - Steps: Rent locker, renew, transfer to another member, update member locker
  - Expected result: Locker state transitions are valid; wrong-company access is blocked
  - Related modules: `am_locker`, `am_fitness`, `am_view_access`
  - Priority: High
- [ ] `STK-01` Stock request and stock send
  - Preconditions: Stock locations/products configured
  - Steps: Create stock request, approve, generate stock send, validate picking
  - Expected result: Request/send states update, sequences assigned, multi-company rules hold
  - Related modules: `am_stock_request`
  - Priority: High
- [ ] `PORT-01` Portal booking visibility and therapy order detail
  - Preconditions: Logged-in portal user has own bookings
  - Steps: Open service/class booking pages, open therapy order detail, access another member’s record
  - Expected result: User sees only own records; invalid access redirects safely
  - Related modules: `am_customer_portal`
  - Priority: High
- [ ] `API-01` API authentication, rate limiting, and logging
  - Preconditions: API user/key exists
  - Steps: Call a representative endpoint with valid key, invalid key, expired key, wrong IP, and rate limit exceeded
  - Expected result: Valid requests succeed; invalid cases return explicit error; request log entries capture status and sanitized data
  - Related modules: `am_mobile_api`, `am_mobile_qr_kiosk`, `am_auth_ip`
  - Priority: High
- [ ] `API-02` Mobile member/package/booking endpoints
  - Preconditions: API auth set up
  - Steps: Query members, profiles, packages, bookings, attendance, and segments; update profile and picture
  - Expected result: GET/POST routes return expected JSON/HTTP content and preserve auth scope
  - Related modules: `am_mobile_api`
  - Priority: High
- [ ] `API-03` Fitness class mobile booking endpoints
  - Preconditions: Class data and packages exist
  - Steps: Request available spots, book class, select spot, cancel, view waiting list, class type, studio
  - Expected result: Class booking API respects capacity and state transitions
  - Related modules: `am_mobile_api`
  - Priority: High
- [ ] `API-04` PT mobile endpoints
  - Preconditions: PT schedule and trainers exist
  - Steps: Fetch available slots, book, edit, cancel, list member bookings, trainers, check-in, sessions
  - Expected result: PT API respects availability and booking ownership
  - Related modules: `am_mobile_api`
  - Priority: High
- [ ] `API-05` Wellness mobile endpoints
  - Preconditions: Wellness services and therapists exist
  - Steps: Fetch therapists/service availability, book, cancel
  - Expected result: Wellness API creates/cancels orders and returns stable error responses
  - Related modules: `am_mobile_api`
  - Priority: High
- [ ] `API-06` Sales mobile endpoints
  - Preconditions: Catalog, sale, and payment config exist
  - Steps: Fetch packages/products, create order, process payment, send invoice, delivery status, trial package
  - Expected result: Sale API creates order and payment artifacts without duplicate invoices
  - Related modules: `am_mobile_api`
  - Priority: High
- [ ] `API-07` QR token issue for kiosk
  - Preconditions: API key configured and member exists
  - Steps: Post QR request with membership and coordinates
  - Expected result: Token is issued, QR payload generated, invalid input returns structured error
  - Related modules: `am_mobile_qr_kiosk`, `am_mobile_api`
  - Priority: High
- [ ] `API-08` Lead and loyalty endpoints
  - Preconditions: API user with permission exists
  - Steps: Create lead, fetch/add loyalty points
  - Expected result: Lead creation and loyalty changes are logged and permission-bound
  - Related modules: `am_mobile_api`
  - Priority: High
- [ ] `API-09` Employee/branch lookup endpoints
  - Preconditions: Staff and branches exist
  - Steps: Query branch list, job positions, employee list, availability, create/get employee
  - Expected result: Lookup data returned correctly; missing parameters return clear errors
  - Related modules: `am_mobile_api`
  - Priority: Medium
- [ ] `RPT-01` Business dashboards and daily closing
  - Preconditions: Sales and attendance data exist
  - Steps: Open dashboard, generate daily closing, run instructor fee report, inspect ranking board
  - Expected result: Dashboard metrics reconcile to source transactions and closing data
  - Related modules: `am_business_report`
  - Priority: High
- [ ] `RPT-02` Partner summary and combined booking view
  - Preconditions: Member has mixed bookings
  - Steps: Open partner summary and combined booking view
  - Expected result: Cross-module booking summary is accurate and filterable
  - Related modules: `am_partner_summary`, `am_combined_booking_view`
  - Priority: Medium
- [ ] `CRON-01` Notifications and scheduled jobs
  - Preconditions: Cron queue and templates configured
  - Steps: Trigger cron jobs for notifications, instructor fee, mobile sync
  - Expected result: Jobs run once, enqueue/send the right records, no duplicate notifications
  - Related modules: `am_mobile_notification`, `am_business_report`, `am_mobile_apps`
  - Priority: High
- [ ] `ACC-01` Daily invoice summary export/sync
  - Preconditions: Posted invoices exist in source company
  - Steps: Generate daily summary locally, push to remote accounting target
  - Expected result: Summary invoice is created with correct account/category totals; remote sync succeeds or fails clearly
  - Related modules: `am_account_webservice`, `am_odoo_accounting_integration`
  - Priority: High

## 4. Security and Access Rights Test Plan

| Role / group | Expected allowed actions | Expected forbidden actions | Record rule / access checks |
|---|---|---|---|
| Admin / System | Full configuration, reports, cancellations, payments, API manager tasks | None beyond core Odoo restrictions | Verify superuser-only paths, especially payment draft/reset and accounting sync |
| Branch Manager | Create/update members, manage bookings, approve packages, lock commission month, view branch reports | Cannot bypass record rules for other branches or unauthorized terminals | Validate `am_master`, `am_view_access`, `am_fitness`, `am_locker`, `am_stock_request`, `am_pos_terminal` rules |
| Area Manager | Cross-branch management where granted | Cannot alter restricted security settings or unrelated company records | Validate multi-company access on branch/locker/stock/session records |
| Customer Service / Supervisor | Create partners, manage bookings, assist payment flows, update notes | Cannot edit restricted accounting/security records or other members’ portal-only data | Validate partner UI and member update access |
| Wellness Therapist | Manage therapy orders, booking check-in, deduction, receipt printing | Cannot see or edit unrelated finance/security records | Validate wellness groups and multi-company restrictions |
| Fitness Instructor | Manage class schedules, attendance, bookings, and instructor workflow | Cannot change protected master/accounting data | Validate fitness instructor role and class booking rules |
| Sales user | Create sale orders, apply allowed discounts, run payment wizard, use POS terminal context | Cannot approve locked commissions, draft posted payments, or view unauthorized terminals | Validate sale UI, commission lock, and terminal access |
| API User | Use own API key, call permitted endpoints, view own request logs | Cannot see other users’ keys/logs or call unauthorized endpoints | Validate own-record rules on `api.key` and `api.request.log` |
| API Manager | Manage all API keys/logs and revoke keys | None within API module scope | Validate manager rule overrides user-only access |
| Portal member | View own service/class bookings and therapy order details | Cannot access other members’ records | Validate portal routes and redirect behavior |
| Stock request user/approver | Create/approve/send stock requests as assigned | Cannot bypass company/approval rules | Validate stock request/send multi-company rules |
| Period lock user | Manage session/period lock state | Cannot alter locked periods without proper privileges | Validate `period.lock` and sale session restrictions |
| Capability wiring group user | Access only menus/actions wired by capabilities | Hidden menus/actions must stay hidden | Validate `am_view_access` capability groups and menu exposure |

Record rules to validate explicitly:
- Member/company access in `am_master`
- Company-based schedule/booking rules in `am_fitness`
- Portal-only self access in `am_customer_portal`
- API own-record vs manager access in `am_mobile_api`
- Multi-company locker restrictions in `am_locker`
- Multi-company stock request/send restrictions in `am_stock_request`
- Active terminal and allowed-terminal constraints in `am_pos_terminal`
- Period-lock rules in `am_operation_session`

## 5. Accounting / Invoice Test Plan

| Scenario | Checks | Expected journal/account impact | Related modules |
|---|---|---|---|
| Sale order confirmation | Package/booking creation, tender allocation, discount allocation | Sale order lines remain balanced; package creation does not break invoice totals | `am_operation`, `am_sale_discount`, `am_sale_ui` |
| Payment wizard flow | Standard payment, deposit application, voucher application, multi-payment | Correct payment journal, invoice reconciliation, payment state change | `am_sale_payment`, `amore_print` |
| Deposit lifecycle | Create deposit, apply to sale, pay deposit, cancel/refund/forfeit/claim | Deposit journal and sale order links stay consistent; no duplicate consumption | `am_sale_payment` |
| In-house payment plan | Multiple invoices, installment dates, voucher/top-up handling | Correct posted invoices per installment and correct revenue allocation | `am_sale_payment`, `am_package_conversion_payment` |
| Loyalty redemption | Create loyalty line, apply on order confirmation, cancel order | Loyalty balance decreases on confirm and restores on cancel; sale line shows negative redemption line | `am_loyalty` |
| Commission attachment to payments | Commissionable amounts created from paid invoices | Commission lines link to payments; cancelling payments does not leave orphaned commission records | `am_sale_commission`, `am_sale_commission_payment` |
| Commission lock/unlock | Lock month, attempt edits, unlock if allowed | Locked commissions cannot be altered by ordinary users | `am_sale_commission`, `am_view_access` |
| Refund / cancel payment | Cancel posted payment, cancel invoice, verify safeguards | Reconciliation is removed, payment state handling is correct, commission side effects are handled | `am_sale_payment`, `am_sale_commission_payment` |
| Daily invoice summary export/sync | Category totals, remote call payload, missing partner/account errors | Outbound invoice summary uses correct income accounts and remote DB call succeeds or fails explicitly | `am_account_webservice`, `am_odoo_accounting_integration` |

Critical accounting validations:
- Verify income account selection by category and not by product accident
- Verify voucher/deposit/loyalty amounts are not double counted
- Verify tax-inclusive vs tax-exclusive behavior on installments and conversion vouchers
- Verify cancelled payments do not leave posted reconciliations behind
- Verify commission calculations do not mutate posted accounting entries unexpectedly

## 6. API / Integration Test Plan

| Endpoint | Input | Expected output | Error cases | Authentication |
|---|---|---|---|---|
| `POST /amore/api/members` | Member profile payload | Created member response with stable IDs | Missing required fields, duplicate member, invalid JSON | Basic header with API key |
| `GET/POST /amore/api/members/profile` | Member lookup/update payload | Member profile JSON and update acknowledgment | Unknown member, permission denied, malformed JSON | API key |
| `GET/POST /amore/api/members/profile-picture` | Member ID / image data | Image metadata or update result | Invalid file, missing member | API key |
| `GET /amore/api/members/declaration-form-check` and `POST /amore/api/members/declaration-form` | Member declaration state/payload | Form status or updated declaration record | Missing declaration fields, invalid member | API key |
| `GET /amore/api/member/package`, `GET /amore/api/members/packages` | Member identifier | Current packages with status/expiry | Unknown member, expired token/key | API key |
| `GET /amore/api/members/booking`, `GET /amore/api/member/attendance`, `GET /amore/api/member/segments` | Member identifier/date range | Booking/attendance/segment data | Invalid ranges or missing member | API key |
| `GET /amore/api/sales/packages`, `GET /amore/api/sales/products` | None or filter params | Catalog payload | Missing base config, empty catalog | API key |
| `POST /amore/api/sales/create-order`, `POST /amore/api/sales/process-payment`, `POST /amore/api/sales/send-invoice`, `POST /amore/api/sales/get-delivery-status`, `POST /amore/api/sales/claim-trial-package` | Sale payload | Order/payment/invoice/delivery status response | Invalid price, missing partner, duplicate submission | API key |
| `GET /amore/api/fitness-classes`, `POST /amore/api/fitness-classes/book`, `POST /amore/api/fitness-classes/available-spots`, `POST /amore/api/fitness-classes/select-spot`, `POST /amore/api/fitness-classes/cancel`, `GET /amore/api/fitness-classes/waiting-list`, `GET /amore/api/fitness-classes/class-type`, `GET /amore/api/fitness-classes/studio` | Class/booking identifiers | Class lists, booking results, spot allocation, cancellation result | Full class, invalid booking, invalid spot, unauthorized member | API key |
| `POST /amore/api/personal-training/available-slots`, `POST /amore/api/personal-training/book`, `POST /amore/api/personal-training/edit-booking`, `POST /amore/api/personal-training/cancel`, `POST /amore/api/personal-training/member-bookings`, `POST /amore/api/personal-training/trainers`, `POST /amore/api/personal-training/check-in`, `GET /amore/api/personal-training/sessions` | Trainer/session payload | PT slot and session payloads | Invalid trainer, unavailable slot, wrong member | API key |
| `GET /amore/api/wellness-services/available-therapists`, `GET /amore/api/wellness-services/available-service`, `POST /amore/api/wellness-services/book`, `POST /amore/api/wellness-services/cancel` | Wellness booking payload | Therapy availability or booking result | Unavailable therapist/service, invalid package | API key |
| `POST /amore/api/qr/generate` and `POST /amore/api/kiosk/qr-token/issue` | Membership ID, coordinates, branch code | `{success: true, token: ...}` | Missing membership, invalid membership, expired/blocked key, malformed payload | API key; also validate mobile kiosk bridge path |
| `POST /amore/api/leads/create` | Lead payload | Lead created | Missing contact data, bad JSON | API key |
| `GET /amore/api/members/loyalty`, `POST /amore/api/members/loyalty/add` | Loyalty payload | Balance or updated point response | Invalid member, negative points, insufficient balance | API key |
| `GET /amore/api/branch_list`, `GET /amore/api/job_position`, `GET /amore/api/employee_list`, `GET/POST /amore/api/employee_availability`, `GET /amore/api/wellness/therapist_timeslots`, `POST /amore/api/create_employee`, `GET /amore/api/get_employee` | Branch/employee filters | Lookup results | Missing filters, unauthorized access | API key |

API-specific validation:
- Invalid key returns clear auth failure, not a traceback
- Expired key is rejected
- IP whitelist is enforced
- Rate limiting is enforced and logged
- Request logs sanitize sensitive fields like password, token, NRIC, passport
- `api.request.log` stores endpoint/method/status and stays readable only by the correct group

## 7. Current Automated Coverage

The `am_unit_test` addon now covers the following scenarios directly in test files. These are the items that are already handled in this checkout and can be run with Odoo test mode.

### Fully handled by `am_unit_test`
- `SEC-01` Login branch/IP restriction
  - Covered by `custom/am_unit_test/tests/test_auth_ip.py` and `custom/am_unit_test/tests/test_login_branch_selection.py`
  - Verified behavior: IP auto-login, branch selection helpers, and allowed company cookie handling
- `PKG-04` Package extension approval/rejection
  - Covered by `custom/am_unit_test/tests/test_package_extension.py`
  - Verified behavior: reject wizard, direct rejection note, approve/cancel/reset lifecycle
- `LOCK-01` Locker rental, renewal, and transfer
  - Covered by `custom/am_unit_test/tests/test_locker.py`
  - Verified behavior: locker grid creation, partner locker counters, company-based access guards
- `STK-01` Stock request and stock send
  - Covered by `custom/am_unit_test/tests/test_stock_request.py`
  - Verified behavior: request state transitions, validation guards, cancel flow

### Partially handled by `am_unit_test`
- `API-01` API authentication, rate limiting, and logging
  - Covered by `custom/am_unit_test/tests/test_api_key.py` and `custom/am_unit_test/tests/test_auth_ip.py`
  - Verified behavior: API key lifecycle, request logging, log sanitizing, expired/whitelisted validation
- `COMM-01` Commission calculation and month lock
  - Covered by `custom/am_unit_test/tests/test_commission.py`
  - Verified behavior: commission range lookup, config wizard defaults/update, branch target reset, employee target achievement
- `FIT-MAN-01` Create a fitness booking manually in Odoo
  - Covered by `custom/am_unit_test/tests/test_fitness.py`, but only at helper/wizard level
- `WEL-MAN-01` Create a wellness booking manually in Odoo
  - Covered by `custom/am_unit_test/tests/test_wellness.py`, but only at helper/wizard level
- `PT-MAN-01` Create a personal trainer booking manually in Odoo
  - Covered by `custom/am_unit_test/tests/test_personal_trainer.py`, but only at helper/wizard level
- `SALE-01` Sale payment with discount, referral, loyalty, and deposit
  - Covered across `custom/am_unit_test/tests/test_discount.py`, `custom/am_unit_test/tests/test_referral.py`, `custom/am_unit_test/tests/test_loyalty.py`, and `custom/am_unit_test/tests/test_sale_payment.py`
  - The integrated sale journey is still split across smaller tests
- `API-02` to `API-09`
  - Covered by helper-level tests in `custom/am_unit_test/tests/test_mobile_api.py`
  - HTTP controller and browser-level endpoint coverage still needs dedicated `HttpCase` tests

### Not yet covered by automated scenario tests
- `MBR-01` Member registration and profile maintenance
- `FIT-MOB-01` Book a fitness class from the mobile/API flow
- `WEL-MOB-01` Book a wellness service from the mobile/API flow
- `PT-MOB-01` Book a PT session from the mobile/API flow
- `PKG-01` Purchase service package
- `PKG-02` Purchase credit/combo package
- `PKG-03` Package conversion flow
- `FIT-03` Instructor attendance and fee reporting
- `PORT-01` Portal booking visibility and therapy order detail
- `SALE-02` Invoice payment with multiple payments
- `SALE-03` In-house payment plan with installment invoices
- `SALE-04` Cancel payment and refund guardrails
- `RPT-01` Business dashboards and daily closing

### Notes
- The current suite is intentionally heavy on model and wizard tests because those are stable, fast, and easy to run in CI.
- Browser journeys, portal pages, and full HTTP controller scenarios should be added as `HttpCase` or browser-driven tests when we want true end-to-end coverage.
- If a scenario is listed above as handled, there is now a matching test file in `am_unit_test`; if it is not listed, there is still no dedicated scenario test in the suite.

## 8. Regression Test Checklist
- Member creation, update, and NRIC update still work
- Booking creation, cancellation, waiting-list promotion, and spot selection still work
- Package extension approve/reject/reset flows still work
- Package deduction and package usage are not double-counted
- Sale discounts, FOC, referrals, loyalty, and deposits still calculate correctly together
- Invoice posting, multi-payment, and cancellation/reconciliation still work
- Commission locking, unlocking, and export still work
- Portal pages still show only the logged-in member’s data
- API endpoints still authenticate, log, and sanitize correctly
- Kiosk/monitor/QR flows still operate under multi-company rules
- Locker and stock request record rules still block cross-company access
- Daily closing, instructor fee cron, and notification cron still run without duplicate writes
- Remote accounting sync and daily invoice summary still produce valid payloads

## 9. Smoke Test Checklist
- Log in as admin, branch manager, and member
- Open member form and confirm core fields load
- Create one sale order and run the payment wizard
- Confirm one fitness class booking and one wellness booking
- Issue one QR token for kiosk use
- Open portal booking pages as the member
- Open POS terminal switcher and confirm a visible terminal is selected
- Run one report/dashboard page
- Confirm one API request succeeds and one invalid API key is rejected
- Confirm one stock request and one locker screen open
- Confirm no traceback appears in the UI

## 10. UAT Checklist
- Front desk can create and update members
- Front desk can book fitness classes and wellness sessions
- Front desk can take payment, apply deposits, and print receipts
- Managers can approve or reject package extensions
- Instructors can register attendance and view their own data
- Therapists can manage therapy orders and deductions
- Members can see their own portal bookings only
- Mobile app can fetch catalogs and create bookings
- QR kiosk can issue a token and complete check-in
- Business users can open daily closing and commission reports
- Accounting can reconcile invoices and payments cleanly
- Stock team can request and send stock without cross-company leakage

## 11. Gaps / Questions
- Which modules are actively in production versus legacy or replacement code?
- Are `am_account_webservice` and `am_odoo_accounting_integration` both live, or is one a migration path?
- What are the exact business rules for no-show, forfeited bookings, and package deduction reversal?
- What is the authoritative refund/cancellation policy for deposits, loyalty, and commission lines?
- Which journals/accounts should be used for deposits, vouchers, conversion top-ups, and commissions?
- What API clients consume these endpoints, and which ones are mandatory for release?
- What are the expected rate limits and IP whitelist policy for each environment?
- Is `am_access_matrix` intentionally empty, deprecated, or waiting for implementation?
- Are portal users ever allowed to edit bookings, or only view them?
- Should the mobile app catalog sync target be validated against staging before each release?
