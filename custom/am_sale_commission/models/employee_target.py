from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import datetime
import dateutil
import logging

_logger = logging.getLogger(__name__)

month_map = [('01', '01')
             , ('02', '02')
             , ('03', '03')
             , ('04', '04')
             , ('05', '05')
             , ('06', '06')
             , ('07', '07')
             , ('08', '08')
             , ('09', '09')
             , ('10', '10')
             , ('11', '11')
             , ('12', '12')]

sale_type_map = [('wellness_product', 'Wellness Product'),
                 ('wellness_package', 'Wellness Package'),
                 ('fitness_package', 'Fitness Package'),
                 ('fitness_product', 'Fitness Product'),
                 ('pt_package', 'PT Package')]


class EmployeeTarget(models.Model):
    _name = 'employee.target'
    _description = 'Employee Target'

    active = fields.Boolean('Active', default=True)
    name = fields.Char('Name', required=True)
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    year = fields.Integer('Year')
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    target_line_ids = fields.One2many('employee.target.line', 'target_id', string='Target Lines')
    wellness_product_target_ids = fields.One2many('employee.target.line', 'target_id', string='Wellness Product Targets', domain=[('sale_type', '=', 'wellness_product')])
    wellness_package_target_ids = fields.One2many('employee.target.line', 'target_id', string='Wellness Package Targets', domain=[('sale_type', '=', 'wellness_package')])
    fitness_package_target_ids = fields.One2many('employee.target.line', 'target_id', string='Fitness Package Targets', domain=[('sale_type', '=', 'fitness_package')])
    fitness_product_target_ids = fields.One2many('employee.target.line', 'target_id', string='Fitness Product Targets', domain=[('sale_type', '=', 'fitness_product')])
    pt_package_target_ids = fields.One2many('employee.target.line', 'target_id', string='PT Package Targets', domain=[('sale_type', '=', 'pt_package')])

    def button_reset_target(self):
        self.ensure_one()
        self.target_line_ids.unlink()
        for month in month_map:
            for sale_type in sale_type_map:
                self.env['employee.target.line'].create({
                    'target_id': self.id,
                    'month': month[0],
                    'sale_type': sale_type[0],
                    'target_value': 0.0,  # Default target value
                })

    def compute_achievement(self, month='01'):
        self.ensure_one()
        if not self.year:
            raise UserError("Year must be set to compute achievement.")

        date_start = datetime.date(self.year, int(month), 1)
        date_end = date_start + dateutil.relativedelta.relativedelta(months=1, days=-1)
        domain = [('date', '>=', date_start), ('date', '<=', date_end), ('employee_id', '=', self.employee_id.id)]
        commission_line_ids = self.env['staff.commission.line'].search(domain)
        sale_type_total = {
            'wellness_product': 0.0,
            'wellness_package': 0.0,
            'fitness_product': 0.0,
            'fitness_package': 0.0,
            'pt_package': 0.0,
        }
        for line in commission_line_ids:
            sale_type_total[line.sale_type] += line.allocated_amount

        for target_line in self.target_line_ids.filtered(lambda l: l.month == month):
            target_line.achieved_value = sale_type_total.get(target_line.sale_type, 0.0)


class EmployeeTargetLine(models.Model):
    _name = 'employee.target.line'
    _description = 'Employee Target Line'

    target_id = fields.Many2one('employee.target', string='Target', required=True)
    month = fields.Selection(month_map, string='Month', required=True)
    sale_type = fields.Selection(sale_type_map, required=True, string='Sale Type')
    target_value = fields.Float('Target Value')
    achieved_value = fields.Float('Achieved Value')