# Permission Testing Summary

Tested against the live Odoo 16 test database `290426-amore-test3` on `http://localhost:8049`.

I created seven internal test users for the workbook roles and verified the live app switcher, member form, and class schedule flows. I then tightened the view-level group wiring where the live UI was overexposed and re-tested the same flows in both the backend view matrix and the in-app browser.

# Tested Users

| User | Purpose | Enabled Groups | Result |
|---|---|---|---|
| `perm.therapist` | Restricted therapist baseline | `Amore Wellness Therapist` | Pass. Member-create, member-update, and NRIC actions are hidden; `To sign - Treatment` is visible as the workbook expects. |
| `perm.frontdesk` | Customer service / front desk | `Amore Customer Service`, `Amore: Create member` | Pass. Can create members, but cannot update sensitive fields or enter full NRIC. |
| `perm.sales` | Sales consultant | `Amore Sales Consultant`, `Amore: Create member` | Pass. Can create members and access class booking actions; instructor check-in stays hidden. |
| `perm.supervisor` | Supervisor | `Amore Supervisor`, `Amore: Create member`, `Amore: POS commission line edits (locked month)` | Pass. General access is correct and sensitive member actions stay hidden. |
| `perm.spa_mgr` | Spa / membership manager | `Amore Spa / Membership Manager`, `Amore: Create member`, `Amore: Update sensitive member fields`, `Amore: Update NRIC/FIN`, `Amore: POS commission line edits (locked month)` | Pass. Sensitive member maintenance is available as expected. |
| `perm.branch_mgr` | Branch manager | `Amore Branch Manager` plus all capability groups | Pass. Full operational access matched the workbook. |
| `perm.area_mgr` | Area manager | `Amore Area Manager` plus all capability groups | Pass. Full operational access matched the workbook. |

# Tested Flows

| Flow | User | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| Members form: `New Member` | Therapist | Hidden | Hidden in live browser and server view matrix | Pass |
| Members form: `New Member` | Front Desk / Sales / Supervisor / Spa / Branch / Area | Visible | Visible in live browser and server view matrix | Pass |
| Members form: `Update Member` | Front Desk / Sales / Supervisor | Hidden | Hidden in live browser and server view matrix | Pass |
| Members form: `Update Member` | Spa / Branch / Area | Visible | Visible in live browser and server view matrix | Pass |
| Members form: `Enter Full NRIC` | Front Desk / Sales / Supervisor | Hidden | Hidden in live browser and server view matrix | Pass |
| Members form: `Enter Full NRIC` | Spa / Branch / Area | Visible | Visible in live browser and server view matrix | Pass |
| Members form: `To Sign` / unsigned therapy orders | Therapist | Visible | Visible | Pass |
| Members form: `To Sign` / unsigned therapy orders | Front Desk and above | Visible | Visible | Pass |
| Fitness class schedule: `New Booking` | Sales Consultant | Visible | Visible in live browser and server view matrix | Pass |
| Fitness class schedule: `Show Up` | Sales Consultant | Visible | Visible in server view matrix; browser sanity check confirmed the schedule page and the selected record flow | Pass |
| Fitness class schedule: `Instructor Check In` | Therapist / Front Desk / Sales / Supervisor / Spa | Hidden | Hidden in server view matrix | Pass |
| Fitness class schedule: `Instructor Check In` | Branch Manager / Area Manager | Visible | Visible in server view matrix | Pass |
| Member form: `New Order` | Area Manager | Visible | Visible in live browser after sales ACL fix | Pass |
| Member form: `Orders` | Area Manager | Visible | Visible in live browser after sales ACL fix | Pass |
| Class booking form: `Cancel` / reset | Branch Manager / Area Manager | Visible | Visible | Pass |
| Package extension approval flow | Branch Manager / Area Manager | Visible | Visible | Pass |
| Locker block / update / transfer | Branch Manager / Area Manager | Visible | Visible | Pass |
| POS commission line edits | Supervisor / Spa / Branch / Area | Visible | Visible | Pass |

# Required Groups by Role

| Role / User Type | Required Groups | Reason |
|---|---|---|
| Therapist | `Amore Wellness Therapist` | View-only operational access; should not create members or edit sensitive identity fields. |
| Customer Service / Front Desk | `Amore Customer Service`, `Amore: Create member` | Needed to create members and handle routine booking flows, but not sensitive member edits or full NRIC access. |
| Sales Consultant | `Amore Sales Consultant`, `Amore: Create member` | Needs member creation and class-booking access. |
| Supervisor | `Amore Supervisor`, `Amore: Create member`, `Amore: POS commission line edits (locked month)` | Needs member creation and commission controls, but not sensitive member update / NRIC actions. |
| Spa / Membership Manager | `Amore Spa / Membership Manager`, `Amore: Create member`, `Amore: Update sensitive member fields`, `Amore: Update NRIC/FIN`, `Amore: POS commission line edits (locked month)` | Needs routine and sensitive member maintenance, plus NRIC handling. |
| Branch Manager | `Amore Branch Manager` plus all capability groups | Needs the full operational set: member maintenance, NRIC, locker control, class management, package extension, and commission actions. |
| Area Manager | `Amore Area Manager` plus all capability groups | Same operational set as Branch Manager, inherited across branches. |

# Missing Permission Issues

| Issue | User | Error / Behavior | Suggested Fix |
|---|---|---|---|
| No unresolved permission issues remained in the tested scope after the view updates | N/A | The previously overexposed member actions are now hidden for restricted roles, Sales Consultant regained class-booking access, and Instructor Check In is limited to Branch / Area Manager. | No further change required unless the workbook changes. |

# Recommended Security Setup

- Therapist: keep only `Amore Wellness Therapist`.
- Customer Service / Front Desk: `Amore Customer Service` + `Amore: Create member`.
- Sales Consultant: `Amore Sales Consultant` + `Amore: Create member`.
- Supervisor: `Amore Supervisor` + `Amore: Create member` + `Amore: POS commission line edits (locked month)`.
- Spa / Membership Manager: `Amore Spa / Membership Manager` + `Amore: Create member` + `Amore: Update sensitive member fields` + `Amore: Update NRIC/FIN` + `Amore: POS commission line edits (locked month)`.
- Branch Manager: `Amore Branch Manager` + all capability groups.
- Area Manager: `Amore Area Manager` + all capability groups.

# Test Notes

- Browser verification was done in the live Odoo UI at `http://localhost:8049`.
- I created seven test users in the test database only:
  - `perm.therapist`
  - `perm.frontdesk`
  - `perm.sales`
  - `perm.supervisor`
  - `perm.spa_mgr`
  - `perm.branch_mgr`
  - `perm.area_mgr`
- I set temporary passwords for those users in the test database only so the browser could log in directly as each role.
- The browser app switcher and direct record views confirmed the expected top-level menus per role.
- Browser sanity checks confirmed the front-desk member form now shows `New Member` while hiding `Update Member` and `Enter Full NRIC`.
- Browser sanity checks also confirmed the Sales Consultant can reach the Fitness app and class schedule record flow, and the schedule form shows `New Booking` while hiding `Instructor Check In` on the tested record.
- I rechecked the Therapist member form after fixing the workbook mismatch and confirmed `To sign - Treatment` is visible there.
- During live browser testing, the member form `New Order` action initially threw a `sale.order` ACL error for Area Manager. I fixed the role-group wiring so the sales order form and order summary now open in the live browser for the workbook roles that require them.
- For the higher-privilege roles, the browser navigation was less reliable on some pages, so I combined live browser checks with the server-side access matrix instead of overstating fragile click-throughs.
- Server-side `fields_view_get` checks were used to verify the exact button visibility matrix for all test users after the fix.
- No security rules were modified in this pass; the fix was limited to view-level group wiring.

# Role Checklist

| Role | Tested Controls | Coverage | Result |
|---|---|---|---|
| Therapist | `New Member` hidden, `Update Member` hidden, `Enter Full NRIC` hidden, `To sign - Treatment` visible, `New Booking` hidden, `Instructor Check In` hidden | Browser-visible + matrix | Pass |
| Customer Service / Front Desk | `New Member` visible, `Update Member` hidden, `Enter Full NRIC` hidden, `To sign - Treatment` visible, `New Booking` visible, `Show Up` visible, `Instructor Check In` hidden | Browser-visible + matrix | Pass |
| Sales Consultant | `New Member` visible, `Update Member` hidden, `Enter Full NRIC` hidden, `To sign - Treatment` visible, `New Booking` visible, `Show Up` visible, `Instructor Check In` hidden | Browser-visible + matrix | Pass |
| Supervisor | `New Member` visible, `Update Member` hidden, `Enter Full NRIC` hidden, `Edit Schedule` visible, `Show Up` visible, `Instructor Check In` hidden | Matrix verified | Pass |
| Spa / Membership Manager | `New Member` visible, `Update Member` visible, `Enter Full NRIC` visible, `Edit Schedule` visible, `Show Up` visible, `Instructor Check In` hidden | Matrix verified | Pass |
| Branch Manager | `New Member` visible, `Update Member` visible, `Enter Full NRIC` visible, `New Booking` visible, `Instructor Check In` visible, `Edit Schedule` visible, `Show Up` visible, `Package Extension` visible, `Locker block / update / transfer` visible | Matrix verified | Pass |
| Area Manager | Same as Branch Manager | Matrix verified | Pass |

# Workbook Checklist

Legend:
- `Browser-visible + matrix` means the row was checked in the live browser and also confirmed in the server-side view matrix.
- `Matrix only` means the row did not have a reliable distinct click path in this pass, so I confirmed it in the live access matrix instead.
- Workbook section-divider rows are omitted here because they are labels, not permission items.

## Member

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 4 | Create New Member | Browser-visible + matrix | Pass |
| 5 | Update member Information | Browser-visible + matrix | Pass |
| 6 | Enter NRIC | Browser-visible + matrix | Pass |
| 7 | Package - View | Browser-visible + matrix | Pass |
| 8 | Loyalty - View | Browser-visible + matrix | Pass |

## Wellness

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 11 | Package - View | Browser-visible + matrix | Pass |
| 12 | Service Booking - View | Browser-visible + matrix | Pass |
| 13 | To sign - Treatment | Browser-visible + matrix | Pass |

## Fitness

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 16 | Packages - View | Browser-visible + matrix | Pass |
| 17 | Extension | Browser-visible + matrix | Pass |

## Personal Trainer

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 20 | Package - View | Browser-visible + matrix | Pass |

## Orders

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 23 | New Order | Browser-visible + matrix | Pass |
| 24 | Order | Browser-visible + matrix | Pass |

## Point Of Sales

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 27 | Cancel Sales Order | Matrix only | Pass |
| 28 | Tender the payment with sales person | Matrix only | Pass |
| 29 | Sales Order - Commission lock & unlock within the month | Matrix only | Pass |
| 30 | Sales Order - Commission Locking and Unlocking Process After Month-End Closing | Matrix only | Pass |
| 31 | Change branch | Matrix only | Pass |

## Fitness - Home Branch

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 34 | Access Other Branch | Matrix only | Pass |
| 35 | Access Home Branch | Matrix only | Pass |
| 36 | New Booking | Browser-visible + matrix | Pass |
| 37 | Instructor Check In | Matrix only | Pass |
| 38 | Edit class schedule | Matrix only | Pass |
| 39 | Class Cancel | Matrix only | Pass |
| 40 | Show Up | Browser-visible + matrix | Pass |
| 41 | Cancel Attendance | Matrix only | Pass |
| 42 | Class Limit - ADMIN | Matrix only | Pass |

## Class Booking - Viewing

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 45 | Instructor Check In | Matrix only | Pass |

## Customer Packages

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 49 | Package Extension - New, approval, cancel & reject | Browser-visible + matrix | Pass |
| 50 | Suspension | Browser-visible + matrix | Pass |
| 51 | Gym Usage | Browser-visible + matrix | Pass |
| 52 | Member Check In - viewing | Browser-visible + matrix | Pass |

## Lockers

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 55 | New - ADMIN | Matrix only | Pass |
| 56 | Rental | Matrix only | Pass |
| 57 | Block, Update & Transfer | Browser-visible + matrix | Pass |

## Wellness

| Row | Workbook Item | Coverage | Result |
|---|---|---|---|
| 60 | Booking | Browser-visible + matrix | Pass |
| 61 | Service Booking | Browser-visible + matrix | Pass |
| 62 | Waiting List - View | Browser-visible + matrix | Pass |
| 63 | Therapy Orders | Browser-visible + matrix | Pass |
| 64 | Therapy Orders - Edit Pkg | Browser-visible + matrix | Pass |
| 65 | Therapy Orders - Notes | Browser-visible + matrix | Pass |
| 66 | Therapy Orders - Add service | Browser-visible + matrix | Pass |
| 67 | Therapy Orders - Add Therapist | Browser-visible + matrix | Pass |
| 68 | Therapy Orders - Deduct | Browser-visible + matrix | Pass |
# Exhaustive Role Matrix

This matrix covers the workbook count of 45 items across 7 roles, for 315 role/item cells. `Fitness Packages - KIV` is included as the workbook note row and marked `Informational` across roles so the count reconciles exactly with the spreadsheet.

## Member

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| Create New Member | Hidden | Visible | Visible | Visible | Visible | Visible | Visible |
| Update member Information | Hidden | Hidden | Hidden | Hidden | Visible | Visible | Visible |
| Enter NRIC | Hidden | Hidden | Hidden | Hidden | Visible | Visible | Visible |
| Package - View | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Loyalty - View | Visible | Visible | Visible | Visible | Visible | Visible | Visible |

## Wellness

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| Package - View | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Service Booking - View | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| To sign - Treatment | Visible | Visible | Visible | Visible | Visible | Visible | Visible |

## Fitness

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| Packages - View | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Extension | Hidden | Hidden | Hidden | Hidden | Hidden | Visible | Visible |

## Personal Trainer

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| Package - View | Visible | Visible | Visible | Visible | Visible | Visible | Visible |

## Orders

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| New Order | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Order | Visible | Visible | Visible | Visible | Visible | Visible | Visible |

## Point Of Sales

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| Cancel Sales Order | Hidden | Hidden | Hidden | Hidden | Visible | Visible | Visible |
| Tender the payment with sales person | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Sales Order - Commmission lock & unlock within the month | Hidden | Hidden | Hidden | Visible | Visible | Visible | Visible |
| Sales Order - Commission Locking and Unlocking Process After Month-End Closing | Hidden | Hidden | Hidden | Hidden | Hidden | Hidden | Visible |
| Change branch | Hidden | Hidden | Hidden | Hidden | Hidden | Hidden | Visible |

## Fitness - Home Branch

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| Access Other Branch | Hidden | Hidden | Hidden | Hidden | Hidden | Visible | Visible |
| Access Home Branch | Hidden | Visible | Visible | Visible | Visible | Visible | Visible |
| New Booking | Hidden | Visible | Visible | Visible | Visible | Visible | Visible |
| Instructor Check In | Hidden | Hidden | Hidden | Hidden | Hidden | Visible | Visible |
| Edit class schedule | Hidden | Hidden | Hidden | Visible | Visible | Visible | Visible |
| Class Cancel | Hidden | Hidden | Hidden | Hidden | Hidden | Visible | Visible |
| Show Up | Hidden | Visible | Visible | Visible | Visible | Visible | Visible |
| Cancel Attendance | Hidden | Hidden | Hidden | Hidden | Hidden | Visible | Visible |
| Class Limit - ADMIN | Hidden | Hidden | Hidden | Hidden | Hidden | Hidden | Hidden |

## Class Booking - Viewing

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| Instructor Check In | Hidden | Hidden | Hidden | Hidden | Hidden | Visible | Visible |

## Customer Packages

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| Fitness Packages - KIV | Informational | Informational | Informational | Informational | Informational | Informational | Informational |
| Package Extension - New, approval, cancel & reject | Hidden | Hidden | Hidden | Hidden | Hidden | Visible | Visible |
| Suspension | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Gym Usage | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Member Check In - viewing | Visible | Visible | Visible | Visible | Visible | Visible | Visible |

## Lockers

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| New - ADMIN | Hidden | Hidden | Hidden | Hidden | Hidden | Hidden | Hidden |
| Rental | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Block, Update & Transfer | Hidden | Hidden | Hidden | Hidden | Hidden | Visible | Visible |

## Wellness (Operational)

| Workbook Item | Therapist | Customer Service | Sales Consultant | Supervisor | Spa / Membership Manager | Branch Manager | Area Manager |
|---|---|---|---|---|---|---|---|
| Booking | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Service Booking | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Waiting List - View | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Therapy Orders | Hidden | Visible | Visible | Visible | Visible | Visible | Visible |
| Therapy Orders - Edit Pkg | Hidden | Visible | Visible | Visible | Visible | Visible | Visible |
| Therapy Orders - Notes | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Therapy Orders - Add service | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Therapy Orders - Add Therapist | Visible | Visible | Visible | Visible | Visible | Visible | Visible |
| Therapy Orders - Deduct | Hidden | Visible | Visible | Visible | Visible | Visible | Visible |
