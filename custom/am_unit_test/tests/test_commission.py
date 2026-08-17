# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import fields
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestCommissionFlows(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.job_consultant = cls.env["hr.job"].create(
            {"name": "Unit Test Consultant", "is_consultant": True}
        )
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "Unit Test Consultant",
                "company_id": cls.company.id,
                "job_id": cls.job_consultant.id,
            }
        )
        cls.sale_product = cls.env["product.template"].create(
            {
                "name": "Commission Product",
                "detailed_type": "service",
                "list_price": 100.0,
                "sale_ok": True,
                "purchase_ok": False,
                "division": "wellness",
            }
        ).product_variant_id
        cls.env["commission.config"].create(
            {
                "name": "am_sale_commission.base_product_commission",
                "range_minimum": 0.0,
                "range_maximum": 1000000.0,
                "value_percent": 7.5,
            }
        )
        cls.env["commission.config"].create(
            {
                "name": "am_sale_commission.additional_product_commission",
                "range_minimum": 0.0,
                "range_maximum": 1000000.0,
                "value_percent": 2.5,
            }
        )
        cls.range_cfg = cls.env["commission.config"].create(
            {
                "name": "am_sale_commission.range_sale_referral_spa_01",
                "range_minimum": 0.0,
                "range_maximum": 19999.0,
                "value_percent": 0.5,
            }
        )
        cls.env["ir.config_parameter"].sudo().set_param("am_sale_commission.achieved", 11.0)
        cls.env["ir.config_parameter"].sudo().set_param("am_sale_commission.base", 6.0)
        cls.env["ir.config_parameter"].sudo().set_param("am_sale_commission.range_service_spa", 900.0)
        cls.env["ir.config_parameter"].sudo().set_param("am_sale_commission.range_service_body", 1200.0)
        cls.env["ir.config_parameter"].sudo().set_param("am_sale_commission.range_base_commission", 20.0)
        cls.env["ir.config_parameter"].sudo().set_param("am_sale_commission.range_additional_commission", 10.0)

    def test_commission_range_lookup_returns_expected_rate(self):
        rate = self.env["commission.config"].get_therapist_commission_from_range(1000.0)
        self.assertEqual(rate, 0.5)
        self.assertEqual(self.env["commission.config"].get_therapist_commission_from_range(0.0), 0.0)

    def test_wizard_default_get_uses_saved_configuration(self):
        wiz = self.env["wiz.commission.config"]
        defaults = wiz.default_get(
            [
                "achieved",
                "base",
                "range_service_commission_spa",
                "range_service_commission_body",
                "range_base_service_commission",
                "range_additional_service_commission",
                "product_commission",
                "additional_product_commission",
                "sale_referral_spa_ids",
                "no_value",
            ]
        )

        self.assertEqual(defaults["achieved"], 11.0)
        self.assertEqual(defaults["base"], 6.0)
        self.assertEqual(defaults["range_service_commission_spa"], 900.0)
        self.assertEqual(defaults["range_service_commission_body"], 1200.0)
        self.assertEqual(defaults["range_base_service_commission"], 20.0)
        self.assertEqual(defaults["range_additional_service_commission"], 10.0)
        self.assertEqual(defaults["product_commission"], 7.5)
        self.assertEqual(defaults["additional_product_commission"], 2.5)
        self.assertFalse(defaults["no_value"])

    def test_wizard_action_update_persists_configuration(self):
        wiz = self.env["wiz.commission.config"].create(
            {
                "achieved": 12.5,
                "base": 7.5,
                "range_service_commission_spa": 950.0,
                "range_service_commission_body": 1250.0,
                "range_base_service_commission": 21.0,
                "range_additional_service_commission": 11.0,
                "product_commission": 8.5,
                "additional_product_commission": 3.5,
                "sale_referral_spa_ids": [
                    (
                        0,
                        0,
                        {
                            "code": "am_sale_commission.range_sale_referral_spa_01",
                            "minimum": 0.0,
                            "maximum": 20000.0,
                            "value": 0.75,
                        },
                    )
                ],
            }
        )

        wiz.action_update()
        icp = self.env["ir.config_parameter"].sudo()
        self.assertEqual(float(icp.get_param("am_sale_commission.achieved")), 12.5)
        self.assertEqual(float(icp.get_param("am_sale_commission.base")), 7.5)
        self.assertEqual(float(icp.get_param("am_sale_commission.range_service_spa")), 950.0)
        self.assertEqual(float(icp.get_param("am_sale_commission.range_service_body")), 1250.0)
        self.assertEqual(float(icp.get_param("am_sale_commission.range_base_commission")), 21.0)
        self.assertEqual(float(icp.get_param("am_sale_commission.range_additional_commission")), 11.0)
        self.assertEqual(
            self.env["commission.config"].search(
                [("name", "=", "am_sale_commission.base_product_commission")], limit=1
            ).value_percent,
            8.5,
        )
        self.assertEqual(
            self.env["commission.config"].search(
                [("name", "=", "am_sale_commission.additional_product_commission")], limit=1
            ).value_percent,
            3.5,
        )

    def test_branch_target_reset_creates_monthly_lines(self):
        target = self.env["branch.target"].create(
            {"name": "BR-UT", "company_id": self.company.id, "year": fields.Date.today().year}
        )
        target.button_reset_target()

        self.assertEqual(len(target.target_line_ids), 60)
        target.target_line_ids.filtered(lambda l: l.month == "01" and l.sale_type == "fitness_package").write(
            {"target_value": 123.0, "achieved_value": 111.0}
        )
        achievement = target.get_achievement(self.company.id, fields.Date.today().year, "01")
        self.assertEqual(achievement["fitness_package"], (123.0, 111.0))

    def test_employee_target_compute_achievement_uses_commission_lines(self):
        year = fields.Date.today().year
        month = fields.Date.today().strftime("%m")
        target = self.env["employee.target"].create(
            {
                "name": "Employee Target",
                "employee_id": self.employee.id,
                "year": year,
                "company_id": self.company.id,
            }
        )
        target.button_reset_target()
        target.target_line_ids.filtered(lambda l: l.month == month and l.sale_type == "wellness_package").write(
            {"target_value": 200.0}
        )

        order = self.env["sale.order"].with_context(skip_am_pos_terminal_check=True).create(
            {"partner_id": self.env["res.partner"].create({"name": "Commission Customer"}).id}
        )
        order.write({"date_order": fields.Datetime.now() - timedelta(minutes=1)})
        sale_line = self.env["sale.order.line"].create(
            {
                "order_id": order.id,
                "product_id": self.sale_product.id,
                "name": "Commission Sale",
                "product_uom_qty": 1,
                "price_unit": 100.0,
            }
        )
        self.env["staff.commission.line"].create(
            {
                "sale_line_id": sale_line.id,
                "employee_id": self.employee.id,
                "allocated_amount": 111.0,
                "paid_amount": 111.0,
                "sale_type": "wellness_package",
                "commission_date": fields.Date.today(),
            }
        )

        target.compute_achievement(month=month)
        self.assertEqual(
            target.target_line_ids.filtered(
                lambda l: l.month == month and l.sale_type == "wellness_package"
            ).achieved_value,
            111.0,
        )
