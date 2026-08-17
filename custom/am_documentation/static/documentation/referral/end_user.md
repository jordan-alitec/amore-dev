# Referral — User Guide

> This guide covers the referral programme for new members and referrers. For sale order processing, see the [Sale Orders guide](../sale_ui/end_user.md).

## Overview

The referral programme rewards both the person who introduces a new member (**referrer**) and the new member themselves, depending on the value or duration of their first purchase. When a new member joins and makes a qualifying purchase, both parties may receive free gift products on their sale orders.

Gifts are determined by **referral rules**, which are configured per division (Fitness or Wellness) and evaluated against the new member's first order.

---

## Roles

| Role | Responsibilities |
|---|---|
| **Sales Staff** | Redeem referral gifts on sale orders |
| **Manager / Admin** | Configure referral rules and tiers, view vouchers |

---

## Workflow Summary

```
New member qualifies (introducer set, within 30 days, first purchase)
    │
    ├── Redeems in same order → "Redeem Referral Gift" button
    │       └── Gift lines added to order → confirm → Referrer voucher created
    │
    └── Does NOT redeem in same order → order confirmed
            └── System auto-creates:
                    ├── Referrer voucher (referrer can redeem on their next order)
                    └── Member gift voucher (new member redeems on a later visit)

Referrer's next order → "Redeem Referral Gift" button → referrer gift lines added
New member's later visit → "Redeem Gift Voucher" button → member gift lines added
```

---

## Prerequisites

For a new member to be eligible for the referral programme, **all** of the following must be true:

- The member's contact record has an **Introducer** set (the referrer)
- The member's account was created **within the last 30 days**
- The member has **no prior qualifying purchases** (trial products and referral gift lines do not count)

> If any of these conditions are not met, the referral buttons will not appear and no vouchers will be created automatically.

---

## Referral Rules and Tiers

Referral rules define what gifts are given and under what conditions. Each rule is specific to a **division** and evaluates a **qualifying metric** from the new member's order.

### Rule Types

| Division | Rule Type | Metric used |
|---|---|---|
| **Fitness** | By Month | Total months of fitness products purchased |
| **Wellness** | By Value | Total spend on wellness products |

> For Fitness rules, **Min Value is in months**. For example, enter `12` to require at least 1 year of fitness products.

### Tiers

Each rule has one or more tiers. The system finds the **highest tier** whose minimum value is met by the order.

| Field | Description |
|---|---|
| **Min Value** | Minimum qualifying amount (months or value) for this tier to apply |
| **Recipient** | Who receives a gift — **Referrer Only** or **Both** |
| **Referrer Gifts** | Products added to the referrer's order |
| **New Member Gifts** | Products added to the new member's order (only if recipient is Both) |

**Example — Fitness rule:**

| Min Value | Recipient | Referrer Gifts | New Member Gifts |
|---|---|---|---|
| 0 months | Referrer Only | 1 month PT session | — |
| 12 months | Both | 1 month PT session | 1 month wellness pass |

A new member buying 6 months of fitness matches the first tier — referrer only. A new member buying 12 months or more matches the second tier — both receive a gift.

---

## Redeeming a Gift in the Same Order (New Member)

A new member can redeem their referral gift directly on their first qualifying purchase.

1. Open the new member's draft sale order and add their products
2. Click **Redeem Referral Gift** in the order header
3. The system evaluates the order against active rules:
   - If the order matches a single rule, the gift is applied automatically
   - If multiple rules match, a wizard opens to select the applicable rule
4. If the matched tier gives gifts to the new member (**Both**), the gift products are added as free locked lines
5. Confirm and pay the order as normal — the system automatically creates a **referrer voucher**

> **Redeem Referral Gift** is only visible when the member is eligible (introducer set, within 30 days, no prior purchases) and the order is in **Draft**.

---

## Redeeming a Gift on a Later Visit (New Member)

If the new member's first qualifying order was confirmed **without** redeeming the gift, the system automatically creates a **member gift voucher** for later use — provided the tier gives gifts to both parties.

1. On a later visit, open a new draft sale order for the member (it can be empty)
2. Click **Redeem Gift Voucher** in the order header
3. If the member has one voucher, the gift products are added directly
4. If the member has multiple vouchers, a wizard opens to select which one to use
5. Confirm and pay the order as normal

> **Redeem Gift Voucher** is only visible when the member has an unclaimed member gift voucher and the order is in **Draft**.

> A blue **"This member has a gift voucher to redeem"** alert appears on the member's contact record when an unclaimed voucher exists.

---

## Referrer Redeeming Their Gift

Once the new member's qualifying order is confirmed (by either path), a referrer voucher is created. The referrer can claim their gift on any future draft sale order.

1. Open a draft sale order for the referrer
2. Click **Redeem Referral Gift** in the order header
3. If the referrer has one voucher, the gift products are added directly
4. If the referrer has multiple vouchers (referred more than one person), a wizard opens to select which voucher to use
5. Confirm and pay the order as normal — the voucher is marked as claimed

> A yellow **"This member has a referral voucher"** alert appears on the referrer's contact record when an unclaimed voucher exists.

---

## Cancellation Behaviour

| Scenario | Effect on vouchers |
|---|---|
| Cancel the new member's qualifying order (referrer voucher not yet claimed) | Referrer voucher is cancelled |
| Cancel the new member's qualifying order (referrer voucher already claimed) | **Blocked** — cannot cancel |
| Cancel the new member's qualifying order (member gift voucher not yet claimed) | Member gift voucher is cancelled |
| Cancel the new member's qualifying order (member gift voucher already claimed) | **Blocked** — cannot cancel |
| Cancel the referrer's redemption order | Referrer voucher reverts to **New** and can be reused |
| Cancel the new member's gift redemption order | Member gift voucher reverts to **New** and can be reused |
| Delete a referral gift line from an order | Associated voucher reverts to **New** |

---

## Viewing Vouchers

All referral vouchers are accessible under **Master Config > Referral**:

| Menu | Description |
|---|---|
| **Referral Rules** | Configure divisions, rule types, and tiers |
| **Member Gift Vouchers** | View all member gift vouchers and their states |
| **Referral Vouchers** | View all referrer vouchers and their states |

---

## Status Reference

### Referral Voucher (Referrer)

| Status | Meaning |
|---|---|
| **New** | Created; referrer has not yet redeemed their gift |
| **Claimed** | Referrer has redeemed the gift on a sale order |
| **Cancelled** | Cancelled because the qualifying order was cancelled |

### Member Gift Voucher (New Member)

| Status | Meaning |
|---|---|
| **New** | Created; new member has not yet redeemed their gift |
| **Claimed** | New member has redeemed the gift on a sale order |
| **Cancelled** | Cancelled because the qualifying order was cancelled |

---

## Button Visibility Reference

| Button | Location | Visible when |
|---|---|---|
| **Redeem Referral Gift** | Sale order header | Member is eligible as new member or referrer, order is **Draft** |
| **Redeem Gift Voucher** | Sale order header | Member has an unclaimed member gift voucher, order is **Draft** |

---

## Frequently Asked Questions

**The "Redeem Referral Gift" button is not visible for the new member — why?**
One of the eligibility conditions is not met: the member may not have an introducer set, the account may be older than 30 days, or the member may already have a prior qualifying purchase on record.

**The "Redeem Referral Gift" button is not visible for the referrer — why?**
The referrer has no unclaimed vouchers. Either no new member has confirmed a qualifying order yet, or all vouchers have already been claimed or cancelled.

**No tier matched when clicking "Redeem Referral Gift" — why?**
The products in the order do not meet the minimum threshold of any tier in the applicable rule. For example, a fitness order may be below the minimum months required. Add more products or check the rule configuration.

**Can the new member redeem their gift on the same order as their purchase?**
Yes. Click **Redeem Referral Gift** on the draft order before confirming. The gift lines are added to that order and processed as part of the same transaction.

**What if the new member forgets to redeem and the order is already confirmed?**
If the tier gives gifts to the new member (recipient = Both), a member gift voucher is automatically created at confirmation time. Staff can redeem it on any future order using **Redeem Gift Voucher**.

**Can a member receive more than one referral gift?**
No. The programme is limited to the first qualifying purchase within 30 days of account creation. Subsequent orders do not generate new vouchers.

**What happens if the same member is referred but has already made a purchase?**
If qualifying sale order lines already exist for the member, they are no longer eligible as a new member. No vouchers will be created.
