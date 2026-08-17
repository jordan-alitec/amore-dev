from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import datetime
import math
import logging

_logger = logging.getLogger(__name__)

BIRTHDAY_LOYALTY_MULTIPLIER = 2


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    loyalty_id = fields.Many2one('amore.loyalty', string='Loyalty Record', compute='_compute_loyalty')

    def button_show_loyalty(self):
        self.ensure_one()
        record_ids = self.env['amore.loyalty'].search([('payment_id', '=', self.id)])
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Loyalty',
            'view_mode': 'form',
            'res_model': 'amore.loyalty',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id
        return action

    def action_post(self):
        to_reset_ids = self.filtered(lambda r: r.partner_type == 'customer')
        for pay in to_reset_ids:
            pay.create_loyalty_record()
        super(AccountPayment, self).action_post()

    def create_loyalty_record(self):
        """
        Create loyalty record for customer payment
        """
        self.ensure_one()
        if not self.partner_type == 'customer':
            return
        if self.journal_id.do_not_earn_loyalty:
            return
        # Deposit collection payments do not earn loyalty — points are earned
        # when the deposit is later applied on a sale order (via deposit_journal_id).
        if self.is_deposit_collection:
            return

        existing_loyalty_ids = self.env['amore.loyalty'].search([('payment_id', '=', self.id)])
        if existing_loyalty_ids:
            # Re-activate draft or cancelled records (not expired, not manually reset)
            to_validate_ids = existing_loyalty_ids.filtered(
                lambda r: r.state in ('draft', 'cancelled') and not r.reset_point
            )
            to_validate_ids.write({'state': 'active'})
            return

        earn_str = self.env['ir.config_parameter'].sudo().get_param('sale.loyalty_earn_rate')
        earn_rate = float(earn_str)
        if not earn_rate:
            raise UserError('Earn rate should be different from zero, please check the configuration of loyalty')

        # Compute amount before tax using the company's default sale tax
        sale_tax = self.company_id.account_sale_tax_id
        if sale_tax and sale_tax.amount_type == 'percent' and sale_tax.amount:
            amount_before_tax = self.amount / (1 + sale_tax.amount / 100)
            _logger.info('Loyalty: using pre-tax amount %.4f (tax %.2f%%) instead of gross %.4f',
                         amount_before_tax, sale_tax.amount, self.amount)
        else:
            amount_before_tax = self.amount
            if not sale_tax:
                _logger.warning('Loyalty: no default sale tax configured on company %s, '
                                'using gross amount for points calculation', self.company_id.name)

        # Birthday month multiplier
        birthdate = self.partner_id and self.partner_id.birthdate
        multiplier = 1
        if birthdate:
            if birthdate.month < 12:
                end_period_month = birthdate.month + 1
                end_period_year = self.date.year
            else:
                end_period_month = 1
                end_period_year = self.date.year + 1
            multiplier = datetime.date(year=self.date.year, month=birthdate.month,
                                       day=1) <= self.date < datetime.date(year=end_period_year,
                                                                          month=end_period_month,
                                                                          day=1) and BIRTHDAY_LOYALTY_MULTIPLIER or 1

        expiry_date = datetime.date(self.date.year + 1, 12, 31)

        vals = {
            'partner_id': self.partner_id.id,
            'date': self.date,
            'expiry_date': expiry_date,
            'point': math.ceil(amount_before_tax / earn_rate) * multiplier,
            'balance': math.ceil(amount_before_tax / earn_rate) * multiplier,
            'payment_id': self.id,
            'reset_point': False,
            'state': 'active',
        }
        loyalty_id = self.env['amore.loyalty'].create(vals)
        return loyalty_id

    def reverse_loyalty_record(self):
        """
        Set back to draft loyalty records that are not expired
        """
        self.ensure_one()
        loyalty_ids = self.env['amore.loyalty'].search([('payment_id', '=', self.id)])
        to_reverse_ids = loyalty_ids.filtered(lambda r: r.state != 'expired')
        if to_reverse_ids:
            to_reverse_ids.write({'state': 'cancelled'})
        return

    def action_draft(self):
        for rec in self:
            if rec.state == 'posted':
                rec.reverse_loyalty_record()
        return super(AccountPayment, self).action_draft()

    def _compute_loyalty(self):
        for rec in self:
            loyalty_id = self.env['amore.loyalty'].search([('payment_id', '=', rec.id)])
            rec.loyalty_id = loyalty_id and loyalty_id[0] or False

