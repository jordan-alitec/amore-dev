# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


LOCKER_UPDATE_CAPABILITY = 'am_view_access.cap_locker_block_update_transfer'
LOCKER_RENTAL_CAPABILITY = 'am_view_access.cap_locker_rental'


class BranchLocker(models.Model):
    _inherit = 'branch.locker'

    can_update_locker_info = fields.Boolean(compute='_compute_can_update_locker_info')

    _LOCKER_UPDATE_FIELDS = {
        'name',
        'locker_id',
        'partner_id',
        'rental_start_date',
        'rental_order_id',
        'expiry_date',
        'blocked',
    }

    def _has_locker_update_access(self):
        user = self.env.user
        return user.has_group(LOCKER_UPDATE_CAPABILITY) or user.has_group('base.group_system')

    def _has_locker_rental_access(self):
        user = self.env.user
        return user.has_group(LOCKER_RENTAL_CAPABILITY) or user.has_group('base.group_system')

    def _check_locker_update_access(self):
        if not self._has_locker_update_access():
            raise UserError(_("You do not have permission to update locker information."))

    def _check_locker_rental_access(self):
        if not self._has_locker_rental_access():
            raise UserError(_("You do not have permission to renew locker rental."))

    def _compute_can_update_locker_info(self):
        can_update = self._has_locker_update_access()
        for locker in self:
            locker.can_update_locker_info = can_update

    def write(self, vals):
        if self._LOCKER_UPDATE_FIELDS.intersection(vals):
            if self._is_trusted_rental_lifecycle_write():
                self._check_locker_rental_access()
            else:
                self._check_locker_update_access()
        return super().write(vals)

    def action_open_update_wizard(self):
        self._check_locker_update_access()
        return super().action_open_update_wizard()

    def button_rental_create(self, partner_id=None):
        self.ensure_one()
        self._check_locker_rental_access()

        if self.blocked:
            raise UserError(_("Locker is blocked and cannot be rented."))

        partner_id = partner_id or self.partner_id or False
        wiz_id = self.env['wiz.renew.rental'].create({
            'locker_id': self.id,
            'partner_id': partner_id and partner_id.id or False,
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.renew.rental',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'res_id': wiz_id.id,
            'target': 'new',
        }


class WizUpdateMemberLocker(models.TransientModel):
    _inherit = 'wiz.update.member.locker'

    def _has_locker_update_access(self):
        user = self.env.user
        return user.has_group(LOCKER_UPDATE_CAPABILITY) or user.has_group('base.group_system')

    def _has_locker_rental_access(self):
        user = self.env.user
        return user.has_group(LOCKER_RENTAL_CAPABILITY) or user.has_group('base.group_system')

    def _check_locker_update_access(self):
        if not self._has_locker_update_access():
            raise UserError(_("You do not have permission to update this locker."))

    def _check_locker_rental_access(self):
        if not self._has_locker_rental_access():
            raise UserError(_("You do not have permission to start a locker rental."))

    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self._has_locker_update_access():
            res['allow_update_member'] = True
        return res

    def action_confirm(self):
        self.ensure_one()
        self._check_locker_update_access()
        return self._execute_update()

    def action_rental(self):
        self.ensure_one()
        self._check_locker_rental_access()
        return self.locker_id.button_rental_create(partner_id=self.partner_id)

    def action_transfer_locker(self):
        self.ensure_one()
        self._check_locker_update_access()
        if not self.locker_id or not self.locker_id.partner_id:
            raise UserError(_("No member assigned to this locker."))

        return {
            'name': _('Transfer to Another Locker'),
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.transfer.locker',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'active_id': self.locker_id.id,
                'default_current_locker_id': self.locker_id.id,
                'default_partner_id': self.locker_id.partner_id.id,
            }
        }


class WizTransferLocker(models.TransientModel):
    _inherit = 'wiz.transfer.locker'

    def action_transfer(self):
        self.ensure_one()
        self.current_locker_id._check_locker_update_access()
        self.new_locker_id._check_locker_update_access()
        return self._execute_transfer()


class WizRenewRental(models.TransientModel):
    _inherit = 'wiz.renew.rental'

    def action_confirm(self):
        self.ensure_one()
        self.locker_id._check_locker_rental_access()
        return self.locker_id.create_order(self.partner_id, self.qty)
