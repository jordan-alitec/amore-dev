from odoo import fields, models


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    am_source = fields.Selection(
        selection_add=[('package_conversion', 'Package Conversion')],
        ondelete={'package_conversion': 'set default'},
    )
