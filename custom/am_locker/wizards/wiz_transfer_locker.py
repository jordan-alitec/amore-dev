# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class WizTransferLocker(models.TransientModel):
    _name = 'wiz.transfer.locker'
    _description = 'Transfer Member to Another Locker Wizard'

    current_locker_id = fields.Many2one('branch.locker', string='Current Locker', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Member', readonly=True)
    new_locker_id = fields.Many2one('branch.locker', string='New Locker', required=True)

    @api.model
    def default_get(self, fields):
        res = super(WizTransferLocker, self).default_get(fields)
        
        # Get the current locker from context
        active_id = self.env.context.get('active_id')
        if active_id:
            current_locker = self.env['branch.locker'].browse(active_id)
            res['current_locker_id'] = current_locker.id
            res['partner_id'] = current_locker.partner_id.id if current_locker.partner_id else False
            
        return res

    @api.onchange('current_locker_id')
    def _onchange_current_locker_id(self):
        """Update domain for new_locker_id based on current locker config"""
        domain = []
        if self.current_locker_id:
            domain = [
                ('branch_locker_config_id', '=', self.current_locker_id.branch_locker_config_id.id),
                ('partner_id', '=', False),
                ('blocked', '=', False),
                ('id', '!=', self.current_locker_id.id)
            ]
        return {'domain': {'new_locker_id': domain}}

    def action_transfer(self):
        """Execute the locker transfer"""
        self.ensure_one()
        if not self.env.user.has_group('am_master.group_branch_manager'):
            raise UserError(_("You do not have permission to transfer lockers."))

        return self._execute_transfer()

    def _execute_transfer(self):
        self.ensure_one()
        if not self.partner_id:
            raise UserError("No member found in the current locker.")
        
        if not self.new_locker_id:
            raise UserError("Please select a new locker.")
            
        lockers = self.current_locker_id | self.new_locker_id
        lockers._lock_rental_lifecycle()
        if self.current_locker_id.partner_id != self.partner_id:
            raise UserError("The current locker rental changed before transfer.")
        if self.new_locker_id.state != 'available':
            raise UserError("The selected locker is not available.")
            
        # Validate same config
        if self.current_locker_id.branch_locker_config_id != self.new_locker_id.branch_locker_config_id:
            raise UserError("The new locker must be in the same locker configuration.")

        rental_order = self.current_locker_id.rental_order_id
        if rental_order and not rental_order._locker_matches_applied_lifecycle(
            self.current_locker_id
        ):
            raise UserError("The current locker rental changed before transfer.")

        # Transfer the member
        self.new_locker_id.write({
            'partner_id': self.partner_id.id,
            'rental_start_date': self.current_locker_id.rental_start_date,
            'expiry_date': self.current_locker_id.expiry_date,
            'rental_order_id': rental_order.id,
        })
        if rental_order:
            rental_order.locker_branch_id = self.new_locker_id
        
        # Prepare member info for messages
        member_info = self.partner_id.name
        if self.partner_id.membership:
            member_info += f" [{self.partner_id.membership}]"
        
        # Post message to new locker
        self.new_locker_id.message_post(
            body=f"Member {member_info} transferred from: {self.current_locker_id.name or self.current_locker_id.display_name}"
        )
        
        # Post message to old locker
        self.current_locker_id.message_post(
            body=f"Member {member_info} transferred to: {self.new_locker_id.name or self.new_locker_id.display_name}"
        )
        
        # Clear the original locker
        self.current_locker_id.write({
            'partner_id': False,
            'rental_start_date': False,
            'expiry_date': False,
            'rental_order_id': False,
        })
        
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }
