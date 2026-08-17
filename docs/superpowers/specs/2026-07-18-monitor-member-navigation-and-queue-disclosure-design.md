# Monitor Member Navigation and Queue Disclosure Design

## Goal

Let staff open a member's existing membership form from every monitor member
card while keeping the 24-hour check-in queue compact by default.

## Member Navigation

All cards representing a check-in member become keyboard-accessible buttons:
the Latest Check-In card, unresolved-alert cards, the collapsed recent-checkin
summary, and entries revealed by the queue control. Activating a card opens
the standard `res.partner` form for that card's `member_id` through Odoo's
normal action system. The server remains responsible for ordinary partner-form
access rules.

Existing controls inside a card are excluded from this navigation. Allow Gym,
Cancel, Acknowledge, and View invoice details continue to invoke their current
handlers without opening the member form.

## Check-In Queue Disclosure

The 24-hour Check-In Queue initially renders only its newest record. A button
labelled `View all N check-ins` expands the complete current list; `Show fewer
check-ins` collapses it again. The control is absent for zero or one record.
Refreshes and filters return the queue to its compact state, preventing a
large live update from unexpectedly changing the dashboard layout.

## Constraints and Verification

No monitor RPC, read-model field, bus payload, authorization, or action
semantics change. Static frontend contracts will verify card navigation,
action-control exclusion, collapsed rendering, and queue-toggle labels.
