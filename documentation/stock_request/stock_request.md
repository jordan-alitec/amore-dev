# Stock Request — User Guide

> This guide covers the **Stock Request** flow. For the push-based flow where a branch sends goods without a prior request, see [Stock Send](stock_send.md).

## Overview

The Stock Request flow allows one branch to request stock from another branch. It manages the full transfer cycle: from the initial request, through dispatch by the source branch, to confirmation of receipt — with an approval flow and traceability at every step.

---

## Roles

| Role | Branch | Responsibilities |
|---|---|---|
| **Requesting Branch** | Company A | Creates the request, confirms receipt |
| **Source Branch** | Company B | Reviews the request, sends the stock, can reject or update quantities |

---

## Workflow Summary

```
Draft → Requested → Sent → Received
                 ↘ Rejected
         ↘ Cancelled
```

---

## Step-by-Step Guide

### 1. Creating a Request (Requesting Branch)

1. Go to **Inventory > Stock Requests > Requests Issued**
2. Click **New**
3. Fill in:
   - **Requesting Branch** — your branch (filled automatically)
   - **Source Branch** — the branch you are requesting stock from
   - **Required By** — the date you need the stock
4. In the **Products** tab, add one or more lines:
   - Select the **Product**
   - Enter the **Requested Qty**
5. Click **SUBMIT REQUEST** to send it to the source branch

> The request is now in **Requested** status.

---

### 2. Sending the Stock (Source Branch)

1. Go to **Inventory > Stock Requests > Requests Received**
2. Open the request
3. For each product line, enter the **Transferred Qty** — the quantity you are actually going to send (may differ from what was requested)
4. Click **SEND**

The system will automatically:
- Create and validate a **delivery order** from your warehouse
- Move the request to **Sent** status

> Use the **Source Delivery** button at the top of the form to view the delivery order.

---

### 3. Updating Quantities After Sending (Source Branch)

If you need to correct the transferred quantities after sending (for example, a counting error was discovered):

1. Open the request in **Sent** status
2. Click **UNLOCK** — this enables editing of the quantities
3. Update the **Transferred Qty** values on the relevant lines
4. Click **UPDATE QTY** to apply the changes

The system will update both the delivery order and the receipt order (if it has already been created but not yet validated).

> **Note:** Quantities cannot be updated if the receipt has already been validated by the requesting branch.

---

### 4. Confirming Receipt (Requesting Branch)

Once the stock has physically arrived:

1. Open the request in **Sent** status from **Requests Issued**
2. Verify the quantities
3. Click **RECEIVE**

The system will automatically:
- Create and validate an **incoming receipt** at your warehouse
- Move the request to **Received** status

> Use the **Receipt** button at the top of the form to view the receipt order.

---

### 5. Rejecting a Request (Source Branch)

If the source branch cannot fulfil the request after it has been sent:

1. Open the request in **Sent** status
2. Click **REJECT**

The request moves to **Rejected** status. No receipt will be created at the requesting branch.

---

### 6. Cancelling a Request

A request can be cancelled at any point **before it is sent**:

1. Open the request in **Draft** or **Requested** status
2. Click **CANCEL**

> Requests that have already been sent cannot be cancelled. Contact the source branch to reject the transfer instead.

---

## Status Reference

| Status | Meaning |
|---|---|
| **Draft** | Request created, not yet submitted |
| **Requested** | Submitted to the source branch, awaiting action |
| **Sent** | Source branch has dispatched the stock |
| **Received** | Requesting branch has confirmed receipt |
| **Rejected** | Source branch rejected the transfer after sending |
| **Cancelled** | Request was cancelled before sending |

---

## Navigation

| Menu | Who uses it | What it shows |
|---|---|---|
| **Requests Issued** | Requesting branch | Requests created by your branch |
| **Requests Received** | Source branch | Requests addressed to your branch |

Both menus are found under **Inventory > Stock Requests**.

---

## Smart Buttons

On the stock request form, two smart buttons provide quick access to the related warehouse operations:

- **Source Delivery** — the outgoing delivery created when the source branch clicks SEND
- **Receipt** — the incoming receipt created when the requesting branch clicks RECEIVE

---

## Frequently Asked Questions

**Can both branches see the same request?**
Yes. The security rules ensure the request is visible to both the requesting and source branch.

**Can I request stock from my own branch?**
No. The requesting branch and the source branch must be different.

**Can I delete a request?**
No. Requests cannot be deleted. Cancel them instead.

**Who can unlock and update quantities?**
Only users logged in as the **source branch** can unlock and update transferred quantities. The requesting branch cannot edit quantities after submission.
