# -*- coding: utf-8 -*-

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    mobile_api_default_payment_journal_id = fields.Many2one(
        'account.journal',
        string='Mobile API Default Payment Journal',
        domain="[('type', 'in', ['bank', 'cash']), ('company_id', '=', id)]",
        help='Fallback journal used by /amore/api/sales/process-payment when '
             'is_custom_payment is false or omitted.',
    )
