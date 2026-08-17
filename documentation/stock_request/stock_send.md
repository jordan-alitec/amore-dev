# Stock Send — User Guide

> This guide covers the **Stock Send** flow. For the pull-based flow where a branch requests stock from another, see [Stock Request](stock_request.md).

## Overview

The Stock Send flow allows a branch to push goods to another branch without waiting for a request. The sending branch initiates the transfer and dispatches the goods. The receiving branch then accepts or rejects the incoming stock. If a quantity discrepancy is found, the sending branch can unlock the record, correct the quantities, and resynchronise the delivery order.

---

## Roles

| Role | Branch | Responsibilities |
|---|---|---|
| **Sending Branch** | Company A | Creates the send, dispatches goods, can unlock and correct quantities |
| **Receiving Branch** | Company B | Accepts or rejects the incoming stock |

---

## Workflow Summary

```
Draft → Sent → Received
            ↘ Rejected
↘ Cancelled
```

---

## Step-by-Step Guide

### 1. Creating a Stock Send (Sending Branch)

1. Go to **Inventory > Stock Sends > Sends Issued**
2. Click **New**
3. Fill in:
   - **Sending Branch** — your branch (filled automatically)
   - **Receiving Branch** — the branch you are sending goods to
   - **Send Date** — the date of dispatch
4. In the **Products** tab, add one or more lines:
   - Select the **Product**
   - Enter the **Qty to Send**
5. Click **SEND**

The system will automatically:
- Create and validate a **delivery order** from your warehouse
- Move the record to **Sent** status

> Use the **Delivery** smart button at the top of the form to view the outgoing delivery order.

---

### 2. Accepting the Stock (Receiving Branch)

Once the goods have physically arrived:

1. Go to **Inventory > Stock Sends > Sends Received**
2. Open the send record in **Sent** status
3. Verify the quantities
4. Click **ACCEPT**

The system will automatically:
- Create and validate an **incoming receipt** at your warehouse
- Move the record to **Received** status

> Use the **Receipt** smart button at the top of the form to view the incoming receipt.

---

### 3. Rejecting the Stock (Receiving Branch)

If the receiving branch cannot accept the incoming goods:

1. Open the send record in **Sent** status from **Sends Received**
2. Click **REJECT**

The record moves to **Rejected** status. No receipt is created.

> Quantity discrepancies should be communicated offline to the sending branch so they can correct the quantities (see below).

---

### 4. Correcting Quantities After Dispatch (Sending Branch)

If a quantity discrepancy is identified after the goods have been dispatched (e.g. reported by the receiving branch):

1. Open the send record in **Sent** status from **Sends Issued**
2. Click **UNLOCK** — this enables editing of the quantities
3. Update the **Qty to Send** values on the relevant lines
4. Click **UPDATE QTY** to apply the changes

The system will update:
- The **delivery order** (already validated) — move quantities are rewritten
- The **receipt** (if it has been created but not yet validated) — move quantities are updated accordingly

> **Note:** Quantities cannot be updated if the receipt has already been validated by the receiving branch.

---

### 5. Cancelling a Stock Send

A send can only be cancelled while it is still in **Draft** status (before clicking SEND):

1. Open the send record in **Draft** status
2. Click **CANCEL**

> Once dispatched (Sent status), the record cannot be cancelled. The receiving branch must reject it instead.

---

## Status Reference

| Status | Meaning |
|---|---|
| **Draft** | Send created, goods not yet dispatched |
| **Sent** | Sending branch has dispatched the goods; delivery order validated |
| **Received** | Receiving branch has accepted and confirmed receipt |
| **Rejected** | Receiving branch rejected the incoming stock |
| **Cancelled** | Send was cancelled before dispatch |

---

## Navigation

| Menu | Who uses it | What it shows |
|---|---|---|
| **Sends Issued** | Sending branch | Sends initiated by your branch |
| **Sends Received** | Receiving branch | Sends addressed to your branch |

Both menus are found under **Inventory > Stock Sends**.

---

## Smart Buttons

On the stock send form, two smart buttons provide quick access to the related warehouse operations:

- **Delivery** — the outgoing delivery created when the sending branch clicks SEND
- **Receipt** — the incoming receipt created when the receiving branch clicks ACCEPT

---

## Frequently Asked Questions

**Can both branches see the same send record?**
Yes. The security rules ensure the record is visible to both the sending and receiving branch.

**Can I send stock to my own branch?**
No. The sending branch and the receiving branch must be different.

**Can I delete a send record?**
No. Send records cannot be deleted. Cancel them instead (only possible in Draft status).

**Who can unlock and update quantities?**
Only users logged in as the **sending branch** can unlock and correct quantities. The receiving branch cannot edit quantities.

**What is the difference between Stock Request and Stock Send?**

| | Stock Request | Stock Send |
|---|---|---|
| Initiated by | Receiving branch (pull) | Sending branch (push) |
| Requires a prior request | Yes | No |
| Who dispatches goods | Source branch | Sending branch |
| Who confirms receipt | Requesting branch | Receiving branch |
| Sequence prefix | `SR/yyyy/nnnnn` | `SS/yyyy/nnnnn` |
