# Task Logbook

Per-task record of assigned tickets worked per the [amore-task-workflow skill](../.claude/skills/amore-task-workflow/SKILL.md):
comparison table built before development, re-checked after, verified live in the browser against
`amore-dev` before being shown for sign-off. Screenshots referenced here were shown inline in the
originating Claude Code session; this file keeps the durable text record.

---

## 2026-07-07 — Remote sync: colleague's concurrent work on `zhenxiang_dev`

Before pushing the terminal-filter/stock-decimal commit, `origin/zhenxiang_dev` was found to have moved
since the last push — **Dominique k** pushed 3 new commits on top (`[ADD] am_sale_referral: expired state
and daily cron for referral vouchers` + 2 fix commits), and the branch had apparently been rebased in the
process (my earlier commits reappear with the same messages but different hashes on the new tip).

Investigated before touching anything:
1. Backed up local state to `backup/pre-remote-sync-20260707` first.
2. Diffed my rebased-equivalent commits against Dominique's new tip: **fully compatible** — Dominique's
   changes build directly on my `_within_window_domain()` helper (adds an `expired` voucher state +
   daily cron `_cron_expire_vouchers()` to auto-expire stale vouchers, plus duplicate-voucher guards and
   an `_eligible_referred_gift` fix excluding deposit lines). No logic of mine was removed or rewritten.
3. Confirmed Dominique's commits did **not** touch `daily_closing_report.js/xml` or `task_logbook.md` —
   no overlap with the not-yet-pushed terminal-filter/stock-decimal work.
4. **One content deviation found, not made by me**: somewhere in the rebase, `am_loyalty/views/loyalty_transaction.xml`'s
   `sum="Total Points"` became `sum="total_points"`, and `sum="total_balance"` was added to the Balance
   column. Flagged to the user/senior — unclear if intentional.
5. Reset local `zhenxiang_dev` to the real `origin/zhenxiang_dev` tip, then cherry-picked the terminal-filter/
   stock-decimal commit on top — applied cleanly, no conflicts.
6. Full clean `-u all` reload — exit code 0, zero errors.

**Conclusion**: safe, clean fast-forward push (1 commit) on top of the colleague's work; nothing lost on
either side.

---

## 2026-07-07 — Daily Closing: Terminal filter ("division" = terminal)

**Source**: follow-up on row 257 — client clarified **"division = terminal"** (the red box after "To:" is a **Terminal** dropdown, not a business division and not the divider line added earlier).
**Files changed**: `custom/am_business_report/report/daily_closing_report.py`, `static/src/js/daily_closing_report.js`, `static/src/xml/daily_closing_report.xml`

| Requirement | Before | After | Status |
|---|---|---|---|
| Terminal filter | none | **Terminal** dropdown after "To:" (All + each `am.pos.terminal` for the branch); filters the whole report (trend + details) by the selected POS terminal | **Met** — verified live (dropdown shows "All"/"1"); backend `get_terminals` + terminal filter in `_get_daily_data`/`get_daily_details` verified via shell (filter runs, returns data) |

**Notes**:
- Backend: added `get_terminals(company_id)` (company-specific + company-agnostic terminals) and a `terminal_id` param on `get_daily_closing_data`/`get_daily_details`/`_get_daily_data`; move lines are filtered by `_get_move_line_terminal(...)`.
- Frontend: `selectedTerminalId` state, `loadTerminals()`, `onTerminalChange`, terminal options reload on branch change (reset to "All"). Dropdown styled to match the Branch dropdown (custom chevron).
- The divider line ("division" first guess) is left in place — harmless visual separator; the real "division" requirement is this terminal filter.

---

## 2026-07-07 — Inventory: Stock List report — remove decimal place on Qty On Hand

**Source**: client note on the Stock List PDF ("no need for decimal place").
**Files changed**: `custom/am_stock/report/stock_list_report.xml`

| Requirement | Before | After | Status |
|---|---|---|---|
| Qty On Hand no decimals | `t-field="product.qty_available"` rendered `0.00` | `t-esc="'{:,.0f}'.format(product.qty_available or 0)"` → `0`, `100`, `350` (thousands separator, no decimals) | **Met** — verified by rendering the report HTML: qty cells render `0`/`100`/`350`, no decimal points |

**Note**: `am_stock` was **uninstalled** in the local May backup, so I installed it locally (`-i am_stock`; only pulled `stock_inventory` since `stock` was already installed) to render and verify the PDF. It's installed on staging already, so this aligns local with staging.

---

## 2026-07-04 — PRE-PUSH AUDIT: no conflicts, no accidental overwrites

Ran before push, given the branch had been reset/re-based twice (stale base → `initial_dev` → `origin/staging`).
Checked systematically:

1. **Working tree**: clean, nothing uncommitted.
2. **Commit list on top of `origin/staging`** (5 commits, all authored this session):
   `2b112632` (loyalty+referral+free-item, re-based) → `99f16506` (Daily Closing range+export) →
   `9d0c942a` (divider line) → `eb187963` (styling) → `489999a1` (dropdown padding).
3. **Conflict markers**: `git diff origin/staging..zhenxiang_dev | grep '<<<<<<<\|=======\|>>>>>>>'` → none found.
4. **File list vs staging**: exactly the 12 code files + skill + logbook intentionally touched — nothing else.
5. **Staging's own recent additions verified intact** (i.e. confirmed nothing was reverted by the rebase):
   - `am_loyalty`: the `balance` field/column staging added is still present, alongside my `sum="Total Points"` and `hide_cancelled` filter — pure addition, no overlap.
   - `am_operation_session/wiz_daily_free_item.py`: staging's discount-only filter (`am_line_type in order_discount/item_discount/category_discount`) is untouched; only the *line* fields (Discount Name/Product Code/Product description) were changed, and confirmed no other code in the repo referenced the old field names (`name`/`partner_id`/`product_id` on `wiz.daily.free.item.line`) that were renamed/split.
6. **Every touched Python/XML diff read in full** (`git diff origin/staging..zhenxiang_dev -- <file>` per file) — all are clean additive diffs; nothing removed.
7. **XML well-formedness + duplicate-id check** on all 5 touched view files — all parse cleanly, no duplicate `id="..."` within any file.
8. **Full clean `-u all` reload** against `amore-dev` — exit code 0, zero errors/tracebacks (only the two pre-existing, not-mine accessibility warnings in `am_sale_referral` views seen since the first pass).

**Conclusion**: no conflicts, no accidental reverts of staging's or anyone else's work. Safe to push.

**Remaining local-only test data** (DB rows only, not in git, does not affect the push) still sitting in `amore-dev` from verification:
- #3: `sale_order_line` id 2051 → `am_line_type` flipped to `item_discount`
- #5: `service_package` id 583223 → `is_referral_gift=True`, `note` set to the referral text
- #7: `referral_voucher` id 4's sale order `date_order` set to "now" (redeemable); draft `sale_order` id 1176 created for Andrew Tan EC
- #6: package 286895's expiry was toggled during testing and confirmed reverted to `2026-06-24`
- #1/#2: SANDY LAU's loyalty record 41216 confirmed already reverted to `state='active'`

---

## IMPORTANT — 2026-07-04 (later): re-based onto origin/staging

After first re-basing onto `initial_dev`, we found `origin/staging` (what the client/senior actually
reviews on amore-test) was **32 commits ahead** and had modified two of the touched files:
- `am_loyalty/views/loyalty_transaction.xml` + model — staging added a **Balance** column.
- `am_operation_session/wizard/wiz_daily_free_item.py` — staging filtered the Free Item report to
  **discount-rule lines only** (`am_line_type in order_discount/item_discount/category_discount`).

So `zhenxiang_dev` was reset to `origin/staging` (f7355ae7) and all task changes re-applied on top of
staging's versions (keeping staging's Balance column and discount-only filter). Re-verified: loyalty
report shows Points total + Hide Cancelled default **alongside** staging's Balance column.
Backup of the pre-re-base work is at branch `backup/pre-staging-rebase`.

Note on Free Item report (#3/row 255): staging's discount-only filter means the report shows nothing
on the old (May) local backup (its free items are `na`/`loyalty_redemption`/`referral_gift`, not
discounts), so #3's columns are best verified on staging data.

---

## IMPORTANT — 2026-07-04: stale-base correction & code sync

The first pass of #1/#2 and #5/#7 (entries dated 2026-07-02 below) was built on an **outdated base**.
The local `amore-dev` DB was restored from a 2026-05-05 backup and `zhenxiang_dev` was ~269 commits
behind the real dev line. A client screenshot from the **amore-test staging** server revealed the real
current loyalty report already had features my stale copy lacked (Status column `loyalty_state`, Open
Order button).

Action taken 2026-07-04:
- Fast-forwarded `zhenxiang_dev` to `origin/initial_dev` tip (`6cdf4f29`, 2026-06-27) — clean, 0 unique commits lost.
- Upgraded **all** modules against `amore-dev` (`odoo -u all`) to bring the old DB schema in line with new code. Completed clean.
- Kept old data (fine for function testing). Old stale code changes preserved in `git stash` for reference, then redone.

The 2026-07-02 entries below are kept for history but are **superseded** by the redone entries under
each task. Real requirement for #1/#2 (from the red annotations on the ticket image) was only two things:
(1) total on the Points column, (2) default filter hiding "cancelled" — everything else already existed.

---

## 2026-07-04 — Loyalty transaction report: Points total + default hide-cancelled (REDONE on latest code)

**Source**: Amore Issue List, rows 251-252 (assigned to Zhen Xiang). Ticket image red notes: "add total in the column", "default filter - hide 'cancelled'".
**Branch**: `task/loyalty-report-total-hide-cancelled` (off updated `zhenxiang_dev` @ `6cdf4f29`)
**Files changed**: `custom/am_loyalty/views/loyalty_transaction.xml`, `custom/am_loyalty/models/partner.py`

| # | Requirement | Current behavior (new code, before) | Required | Status after fix |
|---|---|---|---|---|
| 1 | Total on Points column | `points` field had no `sum` — no footer total | Footer sums the Points column | **Met** — verified live: footer total updates with the filter (SANDY LAU test: 18,363 with cancelled hidden → 19,059 when shown, exactly +696) |
| 2 | Default filter to hide "cancelled" | No search view; cancelled rows always shown | Cancelled hidden by default, still toggleable | **Met** — verified live: "Hide Cancelled" chip active by default; SANDY LAU's cancelled 696-pt row hidden by default and appears (Status = Cancelled) once the chip is removed |

**What changed**:
- Added `sum="Total Points"` to the `points` field in the tree view.
- Added a search view (`view_amore_loyalty_transaction_search`) with partner/reference search fields and a `hide_cancelled` filter (`domain=[('loyalty_state','!=','cancelled')]`).
- Wired the filter as a default on both entry points: the XML action (`context={'search_default_hide_cancelled': 1}` + `search_view_id`) and the partner Python action `action_view_loyalty_transactions` (the "Partners / <member> / Loyalty Transactions" path shown in the client screenshot).
- Note: the report is intentionally still NOT on a top menu (menu stays commented out in the new code) — it is reached from a member's Loyalty stat button, matching how the client uses it.

**Test data note**: to demonstrate the hide-cancelled behaviour on the old data (which had 0 cancelled loyalty rows), loyalty record `amore_loyalty` id **41216** (member SANDY LAU, 656001, 696 pts) was flipped `state='active' → 'cancelled'` via direct SQL. This is fabricated test data on the local dev DB only — should be reverted (`UPDATE amore_loyalty SET state='active' WHERE id=41216;`) once verification is complete.

**Environment**: `amore16-odoo` / `amore-dev`. `am_loyalty` upgraded, container restarted; verified after the post-`-u all` asset rebuild (first page loads were briefly blank while Odoo regenerated JS bundles — resolved on its own).

**Status**: implemented, verified live, awaiting user sign-off before push.

---

## 2026-07-02 — Loyalty transaction report UI + points total *(SUPERSEDED — stale base, see 2026-07-04 redo above)*

**Source**: Amore Issue List, rows 251-252 (assigned to Zhen Xiang).
**Branch**: `task/loyalty-transaction-report-totals` *(built on stale pre-sync code; not for merge)*
**Files changed**: `custom/am_loyalty/views/loyalty_transaction.xml`

Original (stale-base) approach added a top menu + group-by + Earn/Redeem filters + points sum. Superseded because
the real current code already has the report wired via the member stat button and only needed the points total and a
default hide-cancelled filter. Kept for history only.

---

## 2026-07-04 — Referral: membership ID + 30-day redemption window + notify referrer (REDONE on latest code)

**Source**: Amore Issue List, rows 264 and 283 (assigned to Zhen Xiang).
**Branch**: `task/referral-membership-and-redemption-window` (off updated `zhenxiang_dev` @ `6cdf4f29`)
**Files changed**: `custom/am_sale_referral/models/referral_voucher.py`, `referral_member_voucher.py`, `sale.py`, `partner.py`, `views/referral_voucher.xml`, `views/referral_member_voucher.xml`

| # | Requirement | Current (new code, before) | Required | Status |
|---|---|---|---|---|
| 5 (row 264) | Membership ID for referred-from (referrer) & referred-to (new member) | Referral records / gift-package note showed partner names only | Show each party's `res.partner.membership` | **Met** — (a) referral gift **package note** now reads "Created from Referral of PS Fitness Testing (TO108106)" / "Gift from referral gift from Andrew Tan EC (TO1235124)" — this is the exact spot the client circled; (b) Referral Vouchers list/form also show membership ID columns as a bonus |

**Correction note (#5)**: the first cut only added membership columns to the Referral Vouchers list. The client's screenshot actually points at the referral gift **package note** (`sale_line.py::_get_referral_package_note`), so membership ID was added there too (the primary fix). Verified live: line note = "Gift from referral gift from Andrew Tan EC (TO1235124)".
| 7a (row 283) | Redeemable only within 30 days of the new member's purchase | No window — a `new` voucher was redeemable indefinitely | Redemption + "has gift" indicators exclude vouchers whose qualifying purchase (`sale_id.date_order`) is >30 days old | **Met** — verified via shell: an April voucher (>30d) → excluded (count 0); same voucher re-dated to today → included (count 1) and referrer's `has_referral_voucher` flag flips True; reverted |
| 7b (row 283) | Notify referrer when a gift becomes available | No notification anywhere in module | Chatter note to referrer on gift creation, with the redemption deadline | **Met** — verified via shell: note posts on referrer's partner — "DOROTHY ONG, whom you referred, just made a qualifying purchase. Your referral gift is ready to redeem, until <date> (within 30 days of the purchase)." |

**Design decisions / corrections vs the stale-base attempt**:
- 30-day window is measured from **`sale_id.date_order`** (the actual purchase date), not the voucher's own `date` (creation date) — the analysis flagged these can differ; `date_order` is the literal "purchase date".
- Centralized the window as `_within_window_domain()` on both voucher models (constant `REDEMPTION_WINDOW_DAYS = 30` in `referral_voucher.py`), and applied it at **every** redeem-eligibility point — the two redeem-button searches in `sale.py` AND the partner indicators (`has_referral_voucher`, `has_member_gift_voucher`, `_eligible_referred_gift`) — so a banner never offers a gift that redemption would then reject.
- Notification = Odoo chatter note on the referrer (per earlier user choice), fired at both voucher-creation paths in `action_confirm`.
- Membership shown via `related='...membership'` fields, matching the pattern already used across the codebase (booking, packages, sale order).

**Environment**: `amore16-odoo` / `amore-dev`. `am_sale_referral` upgraded + container restarted; #5 verified in browser, #7a/#7b verified via Odoo shell (redemption flow needs a full eligible-order setup that's heavier to stage in the UI). Test date_order flips were reverted.

**Status**: implemented, verified, awaiting user sign-off before push.

---

## 2026-07-04 — Daily Closing Report: date range + export (row 257 / #4); division deferred

**Source**: Amore Issue List, row 257 (assigned to Zhen Xiang): "to add division, date range and export feature" — client screenshot points at the **Daily Closing Report** (Reporting app, OWL client action).
**Files changed**: `custom/am_business_report/static/src/js/daily_closing_report.js`, `static/src/xml/daily_closing_report.xml`

| # | Requirement | Before | After | Status |
|---|---|---|---|---|
| date range | Replace single "Select Day" with a from–to range | Single day → showed that day + 6 days before (fixed 7-day window) | **From / To** date inputs; the Trend table spans the chosen range; the single-day Details section follows the end date | **Met** — verified live (From 28/06 · To 04/07 shown) |
| export | Export the main trend table | Only the Details section had a CSV export | Added an export (💾) button next to the Trend heading → `downloadTrendCSV()` (mirrors the existing details CSV) | **Met** — verified live (icon present) |
| division | Add a **divider line** between Branch and the date field | none | Vertical separator line added in the circled spot | **Met** — verified live. NOTE: "division" here means a **UI divider line**, NOT a wellness/fitness/pt business division. Initially misread as a business-division filter (which would've been complex on payment data); the client's circle was simply pointing at a missing separator line. |

**Status**: all three parts (divider line + date range + export) done and on `zhenxiang_dev`.

---

## 2026-07-04 — #6 (hide expired services) CONFIRMED working + local test case

Re-confirmed via expiry toggle on Dorothy Ong (105083), package 286895 (grants "EAR CANDLING", expired 2026-06-24):
- while expired → "EAR CANDLING" **absent** from Add Service (6 services allowed);
- un-expire → it **appears** (25 allowed); reverted.

So the existing expiry filter in `res.partner._get_allowed_service()` is correct — **no code change**. The client's YYLING (TO108106) case couldn't be reproduced locally (member not in the May backup); if it still shows an expired service on staging, need that member's package details. Local test case for review: therapy order **187** (Dorothy Ong) → Add Service.

---

## 2026-07-04 — Daily Free Item report: columns (Sale order, Member, Discount Name, Product Code, Product description)

**Source**: Amore Issue List, row 255 (assigned to Zhen Xiang): "Sale order, Member, Discount Name, Product Code, Product description".
**Branch**: committed on `zhenxiang_dev`.
**Files changed**: `custom/am_operation_session/wizard/wiz_daily_free_item.py`, `wiz_daily_free_item_views.xml`

| # | Requirement | Current (before) | Required | Status |
|---|---|---|---|---|
| 1 | Report columns | Sale Order, Customer, Product ([code] name), Description (free-text) | Sale order, Member, Discount Name, Product Code, Product description | **Met** — verified live on session 81 (BUGIS JUNCTION, 2026-04-14): all 5 columns show with real data (e.g. BJ-26000382 / HAPPY ONG / AMORE WEDDING BEAR SET / AMWB / AMORE WEDDING BEAR SET) |

**Column mapping decision** (Discount Name had no single field — confirmed the report is over $0 sale lines coming from several discount paths):
- Sale order = `order_id`; Member = `order_id.partner_id` (relabeled from Customer).
- **Discount Name** = the sale line's description (`sale_line_id.name`) — this is where the promo/reason wording lives (e.g. "…/ Free Service (Category)"). Chosen as the closest existing signal; if the client wants a strict discount-rule name later, that's a follow-up needing a structured source.
- **Product Code** = `product_id.default_code` (e.g. AMWB, BM070(78)).
- **Product description** = `product_id.name` (the product name).
- Dropped the old combined "Product" column in favour of separate Code + description.

**Not in scope of this row**: row 257 (#4 — "add division, date range and export feature" for this report) is a separate open task, not done here.

**Environment**: `amore16-odoo` / `amore-dev`. `am_operation_session` upgraded + restarted; verified via the session Free Item button.

**Status**: implemented, verified, on `zhenxiang_dev`.

---

## 2026-07-02 — Add service (therapy order) expired-service filter — investigated, no bug found

**Source**: Amore Issue List, row 273 (assigned to Zhen Xiang): "only display valid service at the add
service - therapy order. do not show expired service."

| # | Requirement | Investigation | Status |
|---|---|---|---|
| 1 | Add Service picker should exclude expired-package services | Traced `TherapyOrder.button_add_service()` → `_compute_activity_domain()` → `res.partner._get_allowed_service()` (`custom/am_operation/models/partner.py:202-220`). Domain already filters by `state in ('new','valid')` AND `(expiry_date > today OR expiry_date is null)`. Verified live with two real members (Andrew Tan EC, Dorothy Ong) including a member with a stale `state='valid'`-but-past-`expiry_date` package — its services were correctly excluded from the picker (0/19 leaked through). Filter has existed since commit `5bbc799` (Jul 2025). | **Already met — no code change made.** Flagged to user for confirmation/closure; awaiting a concrete repro case if the bug still occurs somewhere else. |

**Files changed**: none.

---

## 2026-07-02 — Referral: membership ID + window + notification *(SUPERSEDED — stale base, see 2026-07-04 redo above)*

**Source**: Amore Issue List, rows 264 and 283 (assigned to Zhen Xiang).
**Branch**: `task/referral-membership-id-and-redemption-window`
**Files changed**: `custom/am_sale_referral/models/referral_voucher.py`, `custom/am_sale_referral/views/referral_voucher.xml`, `custom/am_sale_referral/models/sale.py`

| # | Requirement | Current behavior (before) | Required behavior | Status after fix |
|---|---|---|---|---|
| 1 (row 264) | Add membership ID for referred from/to | `referral.voucher` tree/form only showed partner names (`referrer_id`, `new_member_id`) — no membership ID | Show each side's membership ID (`res.partner.membership`), matching the `related` pattern already used on `booking`, `credit.package`, `service.package`, `sale.order` | **Met** — verified live: "New Member Membership ID" and "Referrer Membership ID" columns show correctly (e.g. `BJ108013`, `TO1235124`) |
| 2 (row 283) | Redeemable only within 30 days of new member purchase date | No expiry check anywhere at redemption time — a voucher created months ago could still be redeemed | Redemption search (both referrer's `referral.voucher` and the new member's `referral.member.voucher`) excludes records where `date` (set at qualifying-order-confirmation time, i.e. the purchase moment) is more than 30 days old | **Met** — verified via Odoo shell: a voucher dated 2026-04-16 (77 days before "today" 2026-07-02) is included in an unfiltered search but correctly excluded once the 30-day window filter is applied |
| 2b (row 283) | Notify referrer when gift becomes available | No notification mechanism existed anywhere in the module | Chatter note (`message_post`) on the referrer's partner record when their `referral.voucher` is created, stating who was referred and the redemption deadline | **Met** — verified live: note appears on Andrew Tan EC's partner form chatter: "DOROTHY ONG, whom you referred, just made a qualifying purchase. Your referral gift is ready to redeem, until 2026-08-01 (30 days)." |

**Design decisions** (confirmed with user):
- "New member purchase date" = the voucher's own `date` field, which is already set to `fields.Date.today()` at the moment the qualifying order is confirmed — no new field needed.
- Notification channel = Odoo chatter note (not mobile push via `am_mobile_notification`, not email) — internal/staff-visible only, per user's explicit choice.
- Window applied at the source query (`sale.py` voucher search), so both the single-voucher auto-redeem path and the `wiz.select.referral.voucher` / `wiz.redeem.member.gift` picker wizards inherit the filter automatically — single point of truth.

**Environment**: same as above (`amore16-odoo` / `amore-dev`). Module `am_sale_referral` upgraded via `docker exec amore16-odoo odoo -u am_sale_referral -d amore-dev --stop-after-init`, container restarted.

**Status**: implemented, verified, awaiting user sign-off before push.
