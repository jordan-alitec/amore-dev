# Mobile App Login Behavior

## Current Behavior

Odoo member creation through `/amore/api/members` creates or returns a `res.partner` member record.
The current code does not create a member-facing `res.users` login, portal invitation, password, OTP, or app credential.

Mobile API calls are authenticated with the application API key from `am_mobile_api.api_key`.
That key authenticates the mobile application/backend integration, not an individual member login session.

## Operational Meaning

When a member account is created in Odoo, the user cannot automatically log in to the mobile app using an Odoo password unless the external mobile platform separately creates or links app credentials for that member.

## Out Of Scope For This Change

- No portal user is created for members.
- No password reset or invitation email is sent.
- No new mobile credential, OTP, or login API is introduced.
- Profile sync changes are intentionally skipped for this implementation.
