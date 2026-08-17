from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ComboPackage(models.Model):
    _name = 'combo.package'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Combo Package'

    name = fields.Char('Name', default="New")
    service_package_ids = fields.One2many('service.package', 'combo_package_id', string='Service Packages')
    credit_package_ids = fields.One2many('credit.package', 'combo_package_id', string='Credit Packages')
    partner_id = fields.Many2one('res.partner', 'Member')
    purchase_date = fields.Date('Purchase Date')
    origin = fields.Char('Source Document')
    note = fields.Text('Note', tracking=True)
    start_date = fields.Date('Start Date', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == "New":
                vals['name'] = self.env['ir.sequence'].next_by_code('combo.package') or "New"
        return super(ComboPackage, self).create(vals_list)
