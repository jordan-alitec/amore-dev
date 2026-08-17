from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = 'res.company'
    _description = 'Branch'

    locker_grace_period = fields.Integer('Locker Grace Period')
    deferred_revenue_account_id = fields.Many2one('account.account', 'Deferred Revenue Account')
    revenue_account_id = fields.Many2one('account.account', 'Revenue Account')
    misc_journal_id = fields.Many2one('account.journal', 'Miscellaneous Journal')

    conversion_contra_account_id = fields.Many2one('account.account', string='Conversion Contra Account')
    conversion_pl_account_id = fields.Many2one('account.account', string='Conversion PL Account')
    conversion_journal_id = fields.Many2one('account.journal', string='Conversion Journal')
    voucher_journal_id = fields.Many2one('account.journal', string='Voucher Journal')
    payment_voucher_journal_id = fields.Many2one('account.journal', string='Payment Voucher Journal')
    deposit_journal_id = fields.Many2one(
        'account.journal',
        string='Deposit Applied Journal',
        help='Journal used when an existing customer deposit is applied as payment on a sale order. '
             'Must have "Do Not Earn Loyalty Points" unchecked so loyalty is earned at this point.',
    )
    
    # Fitness Configuration
    max_active_bookings = fields.Integer(
        'Maximum Active Bookings per Member',
        default=10,
        help='Maximum number of active class bookings a member can have at the same time. '
             'Waiting list bookings are not counted toward this limit, but members at the limit '
             'cannot book new waiting list bookings either. Active states: booked, show_up, attended, forfeited.'
    )

    is_fitness_branch = fields.Boolean('Is Fitness Branch', default=True)
    is_wellness_branch = fields.Boolean('Is Wellness Branch', default=True)
    is_pt_branch = fields.Boolean('Is PT Branch', default=True)


class BranchLocker(models.Model):
    _name = 'branch.locker'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Lockers'

    name = fields.Char('Name')
    locker_id = fields.Char('Locker ID')
    partner_id = fields.Many2one('res.partner', 'Member')
    expiry_date = fields.Date('Rental Expiry Date')
    company_id = fields.Many2one('res.company', 'Branch') # deprecated - to be removed

