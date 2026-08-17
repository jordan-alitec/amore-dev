# POS Terminal — User Guide

> This guide explains how **POS terminals** work in the Amore Odoo backend: choosing a terminal from the header, what it affects, and how administrators configure terminals.

## Overview

A **POS terminal** identifies *where* or *which counter* a staff member is working from. Like switching **companies**, you select a terminal from the top bar so that new **sale orders**, **customer invoices**, and **payments** are tagged with that terminal. The terminal field on those documents is **read-only** and is filled automatically; you do not edit it by hand.

---

## Who uses this?

| Role | Typical use |
|---|---|
| **Sales / front desk** | Select the correct terminal when starting a shift so transactions are attributed to the right location |
| **Managers / administrators** | Create and order terminals, assign companies, control visibility, and configure user-level allowed terminals |

---

## Selecting a terminal (backend header)

1. Sign in to Odoo as an internal user (**Settings** users with backend access).
2. In the **top bar** (main navbar), find the **terminal** control (desktop icon and terminal name).
3. Open the dropdown and choose your terminal.

**Notes:**

- Only terminals that apply to your **currently active company (or companies)** appear. Terminals defined for “all companies” always appear when relevant.
- Your administrator may assign an **Allowed POS Terminals** list on your user. If configured, you can only pick terminals from that list.
- If you had an invalid selection (for example after switching companies), the system may **automatically pick** the first available terminal for your environment.
- The **navbar color** may reflect the active terminal’s color so the active terminal is easy to see at a glance.

---

## What happens if no terminal is selected?

For normal **sale transactions** created from the backend, the system expects a valid terminal in context. If none can be resolved, you may see an error asking you to **sign in to a POS terminal** before continuing. Fix this by selecting a terminal from the header (or ask an administrator to ensure a terminal exists and is visible for your company).

If your selected terminal is outside your allowed list, the system blocks the action and asks you to choose an allowed terminal.

---

## Configuration (system administrators)

**Access:** The **POS Terminals** menu is available only to users in the **Settings / Administration** group (`Settings` permission), because the menu item is restricted to system administrators.

**Menu path:** Open the Amore **Configuration** section, then **POS Terminals** (same label as the list view title).

### Terminal fields (summary)

| Field | Purpose |
|---|---|
| **Name** | Display name in the switcher and on documents |
| **Company** | Leave **empty** so the terminal is available in **every** company, or set a specific company so only that company sees it |
| **Show in Odoo** | If disabled, the terminal does not appear in the header switcher (it can still be used for integrations if configured elsewhere) |
| **Header color** | Color used for the navbar accent when this terminal is active |
| **Sequence** | Order of terminals in the dropdown (lower numbers appear first; then name) |

### User-level allowed terminal setup

In **Users & Companies > Users**, administrators can configure **Allowed POS Terminals** on each internal user.

- **If empty:** the user can sign in to any terminal that is visible for their active company context.
- **If set:** the user can sign in only to terminals in that allow-list.
- This is intentionally a **check-in restriction**, not a record rule; terminals can still be visible in reports where needed.

---

## Documents that show the terminal

After a terminal is active in the header:

- **Sales orders** — Terminal appears on the order (including the POS sale form if you use it).
- **Customer invoices and credit notes** — Terminal appears when created from those flows.
- **Payments** — Terminal is stored on the payment when created in context.

You can open the form view of each document to **see** which terminal was used; you typically **cannot** change it there.

---

## Mobile API (for reference)

Sales or payments created through the **Mobile API** do not use the browser switcher. An administrator can set a **Mobile API default terminal** in **Settings** (Mobile API section) so API transactions are still tagged with a terminal. That setting only allows **company-agnostic** (global) terminals.

If you do not use the Mobile API, you can ignore this section.

---

## Tips

- Set **sequence** so the most-used branch or counter appears at the top of the list.
- Use **Show in Odoo** to hide test or integration-only terminals from everyday users while keeping them for technical use.
- After changing companies with the company switcher, check that the terminal list still matches your location; pick another terminal if needed.
