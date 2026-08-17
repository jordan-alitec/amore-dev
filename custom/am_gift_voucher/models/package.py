from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class CreditPackage(models.Model):
    _inherit = "credit.package"

    gift_ids = fields.One2many('amore.voucher', 'origin_credit_package_id', 'Gift')
    gift_count = fields.Integer('Gift Count', compute='_compute_gift_count')

    def _compute_gift_count(self):
        for rec in self:
            rec.gift_count = len(rec.gift_ids)

    def show_gift(self):
        self.ensure_one()
        record_ids = self.gift_ids
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Gift Voucher',
            'view_mode': 'form',
            'res_model': 'amore.voucher',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id
        return action

    def button_add_gift(self):
        self.ensure_one()
        vals = {
            'credit_package_id': self.id
        }
        wiz_id = self.env['wiz.create.gift'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Create Gift',
            'view_mode': 'form',
            'res_model': 'wiz.create.gift',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action


class ServicePackage(models.Model):
    _inherit = "service.package"

    gift_ids = fields.One2many('amore.voucher', 'origin_service_package_id', 'Gift')
    gift_count = fields.Integer('Gift Count', compute='_compute_gift_count')

    def _compute_gift_count(self):
        for rec in self:
            rec.gift_count = len(rec.gift_ids)

    def show_gift(self):
        self.ensure_one()
        record_ids = self.gift_ids
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Gift Voucher',
            'view_mode': 'form',
            'res_model': 'amore.voucher',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id
        return action

    def button_add_gift(self):
        self.ensure_one()
        vals = {
            'service_package_id': self.id
        }
        wiz_id = self.env['wiz.create.gift'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Create Gift',
            'view_mode': 'form',
            'res_model': 'wiz.create.gift',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action

