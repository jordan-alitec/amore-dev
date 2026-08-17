from odoo import models, fields, api


class AccountMove(models.Model):
    _inherit = 'account.move'

    partner_id = fields.Many2one(
        check_company=False)  # deactivate the check for consistency on partner/company when creating an invoice


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    partner_id = fields.Many2one(
        check_company=False)  # deactivate the check for consistency on partner/company when creating a payment
