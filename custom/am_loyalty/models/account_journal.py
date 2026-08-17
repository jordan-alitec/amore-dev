from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    do_not_earn_loyalty = fields.Boolean(
        string='Do Not Earn Loyalty Points',
        help='When checked, payments in this journal will not generate loyalty points. '
             'Use for voucher/deposit journals to avoid double-counting.',
    )
