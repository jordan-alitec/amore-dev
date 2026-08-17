from datetime import timedelta

from odoo import fields
from odoo.tests.common import tagged

from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestAlertO1Invoice(TestCheckinBaseline):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.business_date = fields.Date.from_string("2026-07-15")
        existing_session = cls.env["amore.sale.session"].search(
            [
                ("company_id", "=", cls.env.company.id),
                ("session_date", "=", cls.business_date),
            ],
            limit=1,
        )
        if existing_session:
            existing_session.sudo().write(
                {"close_datetime": False, "closed_by": False}
            )
        cls.checkin = cls.env["member.checkin"].create(
            {
                "partner_id": cls.member.id,
                "company_id": cls.branch.id,
                "checkin_time": fields.Datetime.now(),
                "first_scan_at": fields.Datetime.now(),
                "business_date": cls.business_date,
            }
        )
        cls.invoice_company = cls.branch
        cls.income_account = cls.env["account.account"].search(
            [
                ("company_id", "=", cls.invoice_company.id),
                ("internal_group", "=", "income"),
                ("deprecated", "=", False),
            ],
            limit=1,
        )
        if not cls.income_account:
            cls.income_account = cls.env["account.account"].create(
                {
                    "name": "Task 11 Test Income",
                    "code": "T11INC",
                    "account_type": "income",
                    "company_id": cls.invoice_company.id,
                }
            )
        cls.receivable_account = cls.env["account.account"].search(
            [
                ("company_id", "=", cls.invoice_company.id),
                ("account_type", "=", "asset_receivable"),
                ("deprecated", "=", False),
            ],
            limit=1,
        )
        if not cls.receivable_account:
            cls.receivable_account = cls.env["account.account"].create(
                {
                    "name": "Task 11 Test Receivable",
                    "code": "T11REC",
                    "account_type": "asset_receivable",
                    "reconcile": True,
                    "company_id": cls.invoice_company.id,
                }
            )
        cls.member.with_company(cls.invoice_company).property_account_receivable_id = (
            cls.receivable_account
        )
        cls.sale_journal = cls.env["account.journal"].search(
            [
                ("company_id", "=", cls.invoice_company.id),
                ("type", "=", "sale"),
            ],
            limit=1,
        )
        if not cls.sale_journal:
            cls.sale_journal = cls.env["account.journal"].create(
                {
                    "name": "Task 11 Test Sales",
                    "code": "T11S",
                    "type": "sale",
                    "company_id": cls.invoice_company.id,
                }
            )

    def _invoice(self, amount, state="posted", due_offset=1, currency=None):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.member.id,
                "company_id": self.invoice_company.id,
                "journal_id": self.sale_journal.id,
                "currency_id": (currency or self.invoice_company.currency_id).id,
                "invoice_date": self.business_date,
                "invoice_date_due": self.business_date
                + timedelta(days=due_offset),
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Task 11 invoice fixture",
                            "quantity": 1,
                            "price_unit": amount,
                            "account_id": self.income_account.id,
                        },
                    )
                ],
            }
        )
        if state in {"posted", "cancel"}:
            invoice.action_post()
        if state == "cancel":
            invoice.button_cancel()
        return invoice

    def _set_payment_state(self, invoice, payment_state):
        self.env.cr.execute(
            "UPDATE account_move SET payment_state = %s WHERE id = %s",
            [payment_state, invoice.id],
        )
        invoice.invalidate_recordset(["payment_state"])

    def test_o1_counts_only_posted_positive_residual_above_currency_rounding(self):
        self._invoice(90, state="draft")
        self._invoice(80, state="cancel")
        paid = self._invoice(0)
        self._set_payment_state(paid, "paid")
        partial = self._invoice(45, due_offset=-1)
        self._set_payment_state(partial, "partial")
        self._invoice(35, due_offset=2)
        in_payment = self._invoice(0)
        self._set_payment_state(in_payment, "in_payment")

        result = self.checkin._evaluate_o1_unpaid_invoices()

        self.assertEqual(result["code"], "O1")
        self.assertEqual(
            result["safe_details"],
            {"invoice_count": 2, "has_overdue": True},
        )
        self.assertEqual(
            result["staff_message"], "Member has multiple unpaid invoices."
        )
        self.assertFalse(result.get("source_model"))
        self.assertFalse(result.get("source_res_id"))
        self.assertEqual(
            set(result["safe_details"]), {"invoice_count", "has_overdue"}
        )

    def test_o1_uses_each_invoice_currency_rounding_without_summing_currencies(self):
        coarse_currency = self.env["res.currency"].create(
            {
                "name": "T11",
                "symbol": "T11",
                "rounding": 1.0,
                "decimal_places": 0,
                "active": True,
            }
        )
        self.env["res.currency.rate"].create(
            {
                "currency_id": coarse_currency.id,
                "name": self.business_date,
                "rate": 1.0,
                "company_id": self.invoice_company.id,
            }
        )
        self._invoice(0.4, currency=coarse_currency)
        self._invoice(25, currency=coarse_currency)
        self._invoice(25)

        result = self.checkin._evaluate_o1_unpaid_invoices()

        self.assertEqual(
            result["safe_details"],
            {"invoice_count": 2, "has_overdue": False},
        )
        self.assertNotIn("amount", result["safe_details"])

    def test_o1_returns_no_occurrence_without_eligible_invoices(self):
        self._invoice(0)
        self._invoice(25, state="draft")

        self.assertFalse(self.checkin._evaluate_o1_unpaid_invoices())

    def test_o1_does_not_disclose_invoice_from_another_company(self):
        foreign_company = self.env["res.company"].create(
            {"name": "Task 11 Foreign Invoice Company"}
        )
        foreign_income = self.env["account.account"].create(
            {
                "name": "Task 11 Foreign Income",
                "code": "T11FINC",
                "account_type": "income",
                "company_id": foreign_company.id,
            }
        )
        foreign_receivable = self.env["account.account"].create(
            {
                "name": "Task 11 Foreign Receivable",
                "code": "T11FREC",
                "account_type": "asset_receivable",
                "reconcile": True,
                "company_id": foreign_company.id,
            }
        )
        self.member.with_company(
            foreign_company
        ).property_account_receivable_id = foreign_receivable
        foreign_journal = self.env["account.journal"].create(
            {
                "name": "Task 11 Foreign Sales",
                "code": "T11FS",
                "type": "sale",
                "company_id": foreign_company.id,
            }
        )
        invoice = self.env["account.move"].with_company(foreign_company).create(
            {
                "move_type": "out_invoice",
                "partner_id": self.member.id,
                "company_id": foreign_company.id,
                "journal_id": foreign_journal.id,
                "currency_id": foreign_company.currency_id.id,
                "invoice_date": self.business_date,
                "invoice_date_due": self.business_date + timedelta(days=1),
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Task 11 foreign invoice fixture",
                            "quantity": 1,
                            "price_unit": 25,
                            "account_id": foreign_income.id,
                        },
                    )
                ],
            }
        )
        invoice.action_post()

        self.assertFalse(self.checkin._evaluate_o1_unpaid_invoices())
