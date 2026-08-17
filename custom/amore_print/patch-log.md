Use company email only for sale receipt sender

Changed the sale receipt mail template so the sender uses only the
invoice company email. If no company email is configured, downstream
email actions now skip sending instead of failing on sender lookup.

Files touched:
- `data/mail_template_sale_payment_receipt.xml`
- `__manifest__.py`

Datetime: 2026-07-08 11:25:57 +08

Stop automatic payment receipt emails

Changed the sale payment confirmation override so it no longer force-sends
the Amore receipt email after payment is completed.

Files touched:
- `wizards/wiz_sale_payment.py`
- `__manifest__.py`

Remaining risks:
- The receipt PDF still opens through the existing client action; this change
  only removes the automatic email send.

Receipt report refresh

Updated the Amore receipt PDF layout to better fit the longer receipt
format and present the invoice details in a cleaner ticket-style
layout.

Files touched:
- `report/sale_receipt_report.xml`
- `report/sale_receipt_template.xml`
- `__manifest__.py`

Remaining risks:
- The receipt styling uses hard-coded currency formatting and may need
  another pass if non-SGD invoices must be supported.
