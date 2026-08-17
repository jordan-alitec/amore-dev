from dateutil.relativedelta import relativedelta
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


class BranchTarget(models.Model):
    _name = 'branch.target'
    _description = 'Branch Target'

    active = fields.Boolean('Active', default=True)
    name = fields.Char('Code')
    note = fields.Text('Description')
    company_id = fields.Many2one('res.company', string='Branch')
    percent = fields.Float('Commission Percent')
    year = fields.Integer('Year')

    target_line_ids = fields.One2many('branch.target.line', 'target_id', string='Target Lines')
    wellness_product_target_ids = fields.One2many('branch.target.line', 'target_id', string='Wellness Product Targets', domain=[('sale_type', '=', 'wellness_product')])
    wellness_package_target_ids = fields.One2many('branch.target.line', 'target_id', string='Wellness Package Targets', domain=[('sale_type', '=', 'wellness_package')])
    fitness_package_target_ids = fields.One2many('branch.target.line', 'target_id', string='Fitness Package Targets', domain=[('sale_type', '=', 'fitness_package')])
    fitness_product_target_ids = fields.One2many('branch.target.line', 'target_id', string='Fitness Product Targets', domain=[('sale_type', '=', 'fitness_product')])
    pt_package_target_ids = fields.One2many('branch.target.line', 'target_id', string='PT Package Targets', domain=[('sale_type', '=', 'pt_package')])


    def button_reset_target(self):
        self.ensure_one()
        self.target_line_ids.unlink()
        for month in month_map:
            for sale_type in sale_type_map:
                self.env['branch.target.line'].create({
                    'target_id': self.id,
                    'month': month[0],
                    'sale_type': sale_type[0],
                    'target_value': 0.0,  # Default target value
                })

    def compute_achievement(self, month='01'):
        self.ensure_one()
        date_start = datetime.date(self.year, int(month), 1)
        next_month = date_start + relativedelta(months=1)
        date_end = next_month - datetime.timedelta(days=1)

        domain = [('company_id', '=', self.company_id.id),
                  ('date_order', '>=', date_start),
                  ('date_order', '<=', date_end),
                  ('state', 'in', ['sale', 'done'])]

        order_ids = self.env['sale.order'].search(domain)
        order_line_ids = order_ids.mapped('order_line')
        sale_type_total = {
            'wellness_product': 0.0,
            'wellness_package': 0.0,
            'fitness_product': 0.0,
            'fitness_package': 0.0,
            'pt_package': 0.0,
        }
        for line in order_line_ids:
            sale_type = line.product_id and line.product_id._get_sale_type() or False
            if sale_type:
                sale_type_total[sale_type] += line.tendered_amount

        this_month_target_line_ids = self.target_line_ids.filtered(lambda r: r.month == month)
        for target_line in this_month_target_line_ids:
            amount = sale_type_total.get(target_line.sale_type, 0.0)
            target_line.achieved_value = amount

    @api.model
    def get_achievement(self, company, year, month):
        """
        Given a company (integer), year (integer), and month (string), return the total achievement for that month.
        return a dictionary for:
        {'wellness_product': (taget_value, achieved_value),
         'wellness_package': (taget_value, achieved_value),
         'fitness_product': (taget_value, achieved_value),
         'fitness_package': (taget_value, achieved_value),
         'pt_package': (taget_value, achieved_value)}
        """
        target_id = self.search([('company_id', '=', company), ('year', '=', year)], limit=1)
        no_vals = {
                'wellness_product': (0.0, 0.0),
                'wellness_package': (0.0, 0.0),
                'fitness_product': (0.0, 0.0),
                'fitness_package': (0.0, 0.0),
                'pt_package': (0.0, 0.0)
        }
        if not target_id:
            return no_vals

        target_line_ids = target_id.target_line_ids.filtered(lambda r: r.month == month)
        if not target_line_ids:
            return no_vals


        result_dict = [(r.sale_type,(r.target_value, r.achieved_value)) for r in target_line_ids]
        result = dict(result_dict)
        return result



class BranchTargetLine(models.Model):
    _name = 'branch.target.line'
    _description = 'Branch Target Line'

    target_id = fields.Many2one('branch.target', string='Target')
    sale_type = fields.Selection(sale_type_map, string='Sale Type', default='wellness_product')

    month = fields.Selection(month_map, string='Month', default='01')
    target_value = fields.Float('Target Value')
    achieved_value = fields.Float('Achieved Value')
