from datetime import datetime

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestClassBookingPackageStartDate(TransactionCase):

    def test_new_package_attendance_uses_class_date_for_start(self):
        partner = self.env['res.partner'].create({
            'name': 'Fitness Member',
            'customer_rank': 1,
        })
        product = self.env['product.product'].create({
            'name': 'Fitness Monthly Package',
            'am_type': 'service',
            'division': 'fitness',
            'qty_unit': 'entry',
            'purchased_qty': 12,
            'duration': 1,
            'duration_unit': 'month',
            'class_period_type': 'normal',
        })
        package = self.env['service.package'].create({
            'partner_id': partner.id,
            'product_id': product.id,
            'purchase_date': fields.Date.from_string('2026-07-01'),
            'purchased_qty': 12,
            'qty': 12,
            'origin_duration': 1,
            'duration_unit': 'month',
            'state': 'new',
        })
        booking = self.env['class.booking'].new({
            'partner_id': partner.id,
            'service_package_id': package.id,
            'class_start_datetime': datetime(2026, 7, 3, 9, 30, 0),
        })

        booking._ensure_new_package_starts_on_class_date()
        package.action_validate()

        package.flush_recordset(['start_date', 'expiry_date', 'state'])
        self.assertEqual(package.start_date, fields.Date.from_string('2026-07-03'))
        self.assertEqual(package.expiry_date, fields.Date.from_string('2026-08-02'))
        self.assertEqual(package.state, 'valid')

    def test_existing_package_start_date_is_not_overwritten(self):
        partner = self.env['res.partner'].create({
            'name': 'Existing Fitness Member',
            'customer_rank': 1,
        })
        product = self.env['product.product'].create({
            'name': 'Fitness Weekly Package',
            'am_type': 'service',
            'division': 'fitness',
            'qty_unit': 'entry',
            'purchased_qty': 4,
            'duration': 1,
            'duration_unit': 'week',
            'class_period_type': 'normal',
        })
        original_start = fields.Date.from_string('2026-07-02')
        package = self.env['service.package'].create({
            'partner_id': partner.id,
            'product_id': product.id,
            'purchase_date': fields.Date.from_string('2026-07-01'),
            'purchased_qty': 4,
            'qty': 4,
            'origin_duration': 1,
            'duration_unit': 'week',
            'start_date': original_start,
            'expiry_date': original_start + relativedelta(weeks=1, days=-1),
            'state': 'new',
        })
        booking = self.env['class.booking'].new({
            'partner_id': partner.id,
            'service_package_id': package.id,
            'class_start_datetime': datetime(2026, 7, 3, 9, 30, 0),
        })

        booking._ensure_new_package_starts_on_class_date()

        self.assertEqual(package.start_date, original_start)
