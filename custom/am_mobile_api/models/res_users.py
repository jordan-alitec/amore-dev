# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import UserError

class ResUsers(models.Model):
    _inherit = 'res.users'

    am_api_key_ids = fields.One2many('api.key', 'user_id', 'Mobile API keys')
    api_key_count = fields.Integer('API Key Count', compute='_compute_api_key_count')
    can_use_api = fields.Boolean('Can Use API', default=True, help="Allow this user to generate API keys")

    @api.depends('am_api_key_ids')
    def _compute_api_key_count(self):
        for user in self:
            user.api_key_count = len(user.api_key_ids.filtered('is_active'))

    def action_generate_api_key(self):
        """Generate a new API key for this user"""
        if not self.can_use_api:
            raise UserError("This user is not allowed to generate API keys")
        
        # Generate API key
        api_key_model = self.env['api.key']
        result = api_key_model.generate_api_key(
            self.id,
            f"API Key for {self.name}",
            rate_limit_tier='basic'
        )
        
        # Return wizard to show the generated key
        return {
            'type': 'ir.actions.act_window',
            'name': 'API Key Generated',
            'res_model': 'api.key.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_api_key': result['raw_key'],
                'default_key_preview': result['key_preview'],
                'default_user_id': self.id,
            }
        }

    def action_view_api_keys(self):
        """View user's API keys"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'API Keys - {self.name}',
            'res_model': 'api.key',
            'view_mode': 'tree,form',
            'domain': [('user_id', '=', self.id)],
            'context': {'default_user_id': self.id}
        }

    def action_view_api_usage(self):
        """View API usage statistics"""
        return {
            'type': 'ir.actions.act_window',
            'name': f'API Usage - {self.name}',
            'res_model': 'api.request.log',
            'view_mode': 'tree,graph,pivot',
            'domain': [('user_id', '=', self.id)],
            'context': {'default_user_id': self.id}
        } 