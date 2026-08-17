# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)

class WizUpdateMemberLocker(models.TransientModel):
    _name = 'wiz.update.member.locker'
    _description = 'Update Member Locker Wizard'

    partner_id = fields.Many2one('res.partner', string='Member')
    locker_id = fields.Many2one('branch.locker', string='Locker')
    blocked = fields.Boolean(string='Blocked')
    expiry_date = fields.Date(string='Expiry Date')
    show_transfer_button = fields.Boolean(string='Show Transfer Button', compute='_compute_show_transfer_button')
    locker_has_member = fields.Boolean(string='Locker Has Member', compute='_compute_locker_has_member')
    allow_update_member = fields.Boolean(string='Allow Update Member')
    note = fields.Text('Note')
    data_updated = fields.Boolean('data updated')

    @api.onchange('partner_id', 'blocked', 'expiry_date')
    def _onchange_data_updated(self):
        if not self.locker_id:
            return
        locker = self.locker_id
        self.data_updated = (
            self.partner_id != locker.partner_id
            or self.blocked != locker.blocked
            or self.expiry_date != locker.expiry_date
        )

    @api.model
    def default_get(self, fields_list):
        res = super(WizUpdateMemberLocker, self).default_get(fields_list)
        _logger.info(res)
        user = self.env.user
        allow = user.has_group('am_master.group_branch_manager')
        if allow:
            res['allow_update_member'] = True
        else:
            res['allow_update_member'] = not res.get('partner_id', False)
        
        # Populate expiry_date from locker_id
        locker_id = res.get('locker_id')
        if locker_id:
            locker = self.env['branch.locker'].browse(locker_id)
            if locker and locker.expiry_date:
                res['expiry_date'] = locker.expiry_date
        
        return res

    @api.depends('locker_id')
    def _compute_show_transfer_button(self):
        for rec in self:
            rec.show_transfer_button = bool(rec.locker_id and rec.locker_id.partner_id)

    @api.depends('locker_id')
    def _compute_locker_has_member(self):
        for rec in self:
            rec.locker_has_member = bool(rec.locker_id and rec.locker_id.partner_id)

    def action_confirm(self):
        """Execute the locker update action"""
        self.ensure_one()
        if not self.env.user.has_group('am_master.group_branch_manager'):
            raise UserError(_("You do not have permission to update this locker."))
        return self._execute_update()

    def _execute_update(self):
        """Apply the update after the caller has enforced its access policy."""
        self.ensure_one()
        if not self.locker_id:
            raise UserError("Please select a locker.")

        self.locker_id._lock_rental_lifecycle()
        locker = self.locker_id
        member_changed = locker.partner_id != self.partner_id
        blocked_changed = locker.blocked != self.blocked
        expiry_changed = not self.blocked and locker.expiry_date != self.expiry_date
        vals = {
            'partner_id': self.partner_id.id,
            'blocked': self.blocked,
        }
        if not self.blocked:
            vals['expiry_date'] = self.expiry_date
        if member_changed:
            vals['rental_start_date'] = False
        if member_changed or blocked_changed or expiry_changed:
            vals['rental_order_id'] = False
        locker.write(vals)
        if self.note:
            locker.message_post(body=self.note)
        return {'type': 'ir.actions.client',
                'tag': 'reload',}

    def action_rental(self):
        user = self.env.user
        if not user.has_group('am_master.group_branch_manager') and not user.has_group('am_master.group_wellness_therapist'):
            raise UserError(_("You do not have permission to start a locker rental."))
        return self.locker_id.button_rental_create(partner_id=self.partner_id)

    def action_transfer_locker(self):
        """Open the transfer locker wizard"""
        self.ensure_one()
        if not self.env.user.has_group('am_master.group_branch_manager'):
            raise UserError(_("You do not have permission to transfer lockers."))
        if not self.locker_id or not self.locker_id.partner_id:
            raise UserError("No member assigned to this locker.")
            
        return {
            'name': 'Transfer to Another Locker',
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
