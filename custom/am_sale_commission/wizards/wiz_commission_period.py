from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizCommissionPeriod(models.TransientModel):
    _name = 'wiz.commission.period'
    _description = 'Wizard to select commission period and branch'

    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    month = fields.Selection([('01', 'January'),
                              ('02', 'February'),
                              ('03', 'March'),
                              ('04', 'April'),
                              ('05', 'May'),
                              ('06', 'June'),
                              ('07', 'July'),
                              ('08', 'August'),
                              ('09', 'September'),
                              ('10', 'October'),
                              ('11', 'November'),
                              ('12', 'December')], string='Month', required=True, default=lambda self: fields.Date.today().strftime('%m'))
    year = fields.Integer(string='Year', required=True, default=lambda self: fields.Date.today().year)

    def action_calculate_commission(self):
        self.ensure_one()
        ctx = {'month': self.month, 'year': self.year, 'company_id': self.company_id.id}
        action = self.env.ref('am_sale_commission.am_sale_commission_rule_calculation_server_action_dev').read()[0]
        action['context'] = ctx
        return action