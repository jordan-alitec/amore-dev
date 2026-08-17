from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import date
import logging

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    loyalty_point = fields.Integer('Loyalty Point', compute='_compute_loyalty_point')
    reserved_loyalty_point = fields.Integer('Reserved Loyalty Points', compute='_compute_reserved_loyalty_point')
    loyalty_expiring = fields.Integer('Expiring Loyalty Point', compute='_compute_loyalty_point')
    loyalty_transaction_count = fields.Integer('Loyalty Transactions', compute='_compute_loyalty_transaction_count')

    def _compute_loyalty_point(self):
        today = fields.Date.today()
        for partner in self:
            loyalty_ids = partner._get_valid_loyalty_point()
            amount_lst = loyalty_ids.mapped('balance')
            total_amount = len(amount_lst) > 0 and sum(amount_lst) or 0.0
            partner.loyalty_point = total_amount

            year_end = date(today.year, 12, 31)
            this_year_point_ids = loyalty_ids.filtered(lambda r: r.expiry_date <= year_end)
            this_year_point_lst = this_year_point_ids.mapped('balance')
            partner.loyalty_expiring = this_year_point_lst and sum(this_year_point_lst) or 0

    def _compute_reserved_loyalty_point(self):
        for partner in self:
            domain = [('order_partner_id', '=', partner.id),
                      ('state', 'in', ['draft', 'sent']),
                      ('am_line_type', '=', 'loyalty_redemption')]
            sale_line_data = self.env['sale.order.line'].search_read(domain, ['id'])
            sale_line = [r['id'] for r in sale_line_data]

            res = self.env['sale.line.loyalty'].search_read([('sale_line_id', 'in', sale_line)], ['point_used'])
            usage_detail = [r['point_used'] for r in res]
            partner.reserved_loyalty_point = usage_detail and sum(usage_detail) or 0

    def _compute_loyalty_transaction_count(self):
        for partner in self:
            partner.loyalty_transaction_count = self.env['amore.loyalty.transaction'].search_count([
                ('partner_id', '=', partner.id)
            ])


    def action_view_loyalty(self):
        self.ensure_one()
        domain = [('partner_id', '=', self.id)]
        record_ids = self.env['amore.loyalty'].search(domain)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Payment and Loyalty',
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

    def action_view_loyalty_transactions(self):
        """Open loyalty transaction history for this partner."""
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Loyalty Transactions',
            'res_model': 'amore.loyalty.transaction',
            'view_mode': 'tree',
            'target': 'current',
            'domain': [('partner_id', '=', self.id)],
            'context': {
                'default_partner_id': self.id,
                'search_default_hide_cancelled': 1,
            },
        }
        return action

    def _get_valid_loyalty_point(self):
        """
        For a partner, return the list of valid loyalty points (i.e. amore.loyalty with points that are not expired
        """
        self.ensure_one()
        today = fields.Date.today()
        domain = [('partner_id', '=', self.id), ('state', '=', 'active'),
                  ('balance', '>', 0), ('expiry_date', '>', today)]
        loyalty_ids = self.env['amore.loyalty'].search(domain, order='expiry_date asc')
        return loyalty_ids

    def _consume_loyalty(self, point):
        """
        Deducts loyalty points using a Fifo principle. Only points that are not expired can be consumed
        return [(id, point)], where id is the amore.loyalty and point is the number of loyalty point to be used on this payment
        """
        self.ensure_one()
        if point == 0:
            return []

        available = self.loyalty_point - self.reserved_loyalty_point
        if available < point:
            return []

        loyalty_ids = self._get_valid_loyalty_point()
        available_point_ids = loyalty_ids.filtered(lambda r: r.balance > 0)
        available_point_ids.sorted(key=lambda p: p.expiry_date)
        res = []
        point_to_allocate = point
        for point_id in available_point_ids:
            available_point = point_id.balance

            reserved_point_ids = self.env['sale.line.loyalty'].search([('loyalty_id', '=', point_id.id),
                                                            ('sale_line_id.state', 'in', ['draft', 'sent'])])
            reserved_point = reserved_point_ids.mapped('point_used')
            available_point -= reserved_point and sum(reserved_point) or 0

            if available_point >= point_to_allocate:
                res.append((point_id.id, point_to_allocate))
                break
            else:
                res.append((point_id.id, available_point))
                point_to_allocate -= available_point
        _logger.info(res)
        return res

    def action_open_loyalty_expiry_report(self):
        """Open loyalty expiry report for this partner."""
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Loyalty Expiry',
            'res_model': 'amore.loyalty.expiry.report',
            'view_mode': 'tree,pivot',
            'target': 'current',
            'domain': [('partner_id', '=', self.id)],
            'context': {
                'search_default_group_expiry_year': 1,
            },
        }
        return action


