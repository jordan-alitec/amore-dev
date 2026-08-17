from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import datetime, dateutil
import logging

_logger = logging.getLogger(__name__)


class WizBranchAchievementSelectPeriod(models.TransientModel):
    _name = 'wiz.branch.achievement.select.period'
    _description = 'Wizard to select period for branch/staff achievement'

    create_commission = fields.Boolean('Create Commission')
    year = fields.Integer('Year', required=True, default=lambda self: fields.Date.today().year)
    month = fields.Selection(
        [('01', 'January'), ('02', 'February'), ('03', 'March'),
         ('04', 'April'), ('05', 'May'), ('06', 'June'),
         ('07', 'July'), ('08', 'August'), ('09', 'September'),
         ('10', 'October'), ('11', 'November'), ('12', 'December')],
        string='Month',
        required=True,
        default=lambda self: fields.Date.today().strftime('%m')
    )
    company_id = fields.Many2one(
        'res.company',
        string='Branch',
        required=True,
        default=lambda self: self.env.company.id
    )

    def action_calculate_achievement(self):
        self.ensure_one()
        domain = [('company_id', '=', self.company_id.id), ('year', '=', self.year)]
        target_id = self.env['branch.target'].search(domain, limit=1)
        target_id.compute_achievement(month=self.month)

        employee_target_ids = self.env['employee.target'].search(domain)
        for employee_target in employee_target_ids:
            employee_target.compute_achievement(month=self.month)

    def action_create_commission(self):
        self.ensure_one()
        report_name = f"Commission Report {self.company_id.name} {self.year}-{self.month}"
        date_from = datetime.date(self.year, int(self.month), 1)
        date_to = date_from + dateutil.relativedelta.relativedelta(months=1, days=-1)

        report_vals = {
            'name': report_name,
            'company_id': self.company_id.id,
            'date_from': date_from,
            'date_to': date_to,
        }

        report_id = self.env['commission.report'].create(report_vals)
        report_id.button_compute_commission()

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Commission Report',
            'view_mode': 'form',
            'res_model': 'commission.report',
            'views': [(False, 'form')],
            'target': 'current',
            'res_id': report_id.id,
        }

        return action

