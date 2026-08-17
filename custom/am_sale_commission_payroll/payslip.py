from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

SALE_TYPE = [('wellness_product', 'Wellness Product'),
             ('wellness_package', 'Wellness Package'),
             ('fitness_package', 'Fitness Package'),
             ('fitness_product', 'Fitness Product'),
             ('pt_product', 'PT Product'),
             ('pt_package', 'PT Package'),]

class Payslip(models.Model):
    _inherit = 'hr.payslip'

    def total_sale(self):
        self.ensure_one()
        domain = [('employee_id', '=', self.employee_id.id),
                  ('date', '>=', self.date_from),
                  ('date', '<=', self.date_to)]
        line_ids = self.env['staff.commission.line'].search(domain)
        total = line_ids and sum(line_ids.mapped('allocated_amount')) or 0.0
        return total

    def total_sale_by_type(self, sale_type):
        self.ensure_one()
        domain = [('employee_id', '=', self.employee_id.id),
                  ('date', '>=', self.date_from),
                  ('date', '<=', self.date_to),
                  ('sale_type', '=', sale_type)]
        line_ids = self.env['staff.commission.line'].search(domain)
        total = line_ids and sum(line_ids.mapped('allocated_amount')) or 0.0
        return total

    def total_branch_sale_type(self, sale_type):
        self.ensure_one()
        domain = [('date', '>=', self.date_from),
                  ('date', '<=', self.date_to),
                  ('sale_type', '=', sale_type)]
        line_ids = self.env['staff.commission.line'].search(domain)
        total = line_ids and sum(line_ids.mapped('allocated_amount')) or 0.0
        return total