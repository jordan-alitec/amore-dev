# -*- coding: utf-8 -*-

from odoo import models, fields, api
import secrets
import hashlib
from datetime import datetime, timedelta

class ApiKey(models.Model):
    _name = 'api.key'
    _description = 'API Key Management'
    _order = 'create_date desc'

    name = fields.Char('Key Name', required=True, help="Human-readable name for this API key")
    key_hash = fields.Char('Key Hash', required=True, help="SHA-256 hash of the API key")
    key_preview = fields.Char('Key Preview', compute='_compute_key_preview', store=True)
    user_id = fields.Many2one('res.users', 'User', required=True, ondelete='cascade')
    is_active = fields.Boolean('Active', default=True)
    expiry_date = fields.Datetime('Expiry Date', help="Leave empty for no expiry")
    last_used = fields.Datetime('Last Used', readonly=True)
    usage_count = fields.Integer('Usage Count', default=0, readonly=True)
    rate_limit_tier = fields.Selection([
        ('basic', 'Basic (100 req/hour)'),
        ('premium', 'Premium (1000 req/hour)'),
        ('unlimited', 'Unlimited')
    ], default='basic', required=True)
    ip_whitelist = fields.Text('IP Whitelist', help="Comma-separated IP addresses. Leave empty for no restriction")
    permissions = fields.Text('Permissions', help="JSON array of permissions")
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company)

    @api.depends('key_hash')
    def _compute_key_preview(self):
        for record in self:
            if record.key_hash:
                # Store first 8 chars for identification (not secure info)
                record.key_preview = record.key_hash[:8] + '...'
            else:
                record.key_preview = False

    @api.model
    def generate_api_key(self, user_id, name, expiry_days=None, rate_limit_tier='basic'):
        """Generate a new API key for a user"""
        # Generate secure random key (32 bytes = 256 bits)
        raw_key = secrets.token_urlsafe(32)
        
        # Hash the key for storage
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        
        # Set expiry if specified
        expiry_date = False
        if expiry_days:
            expiry_date = datetime.now() + timedelta(days=expiry_days)
        
        # Create API key record
        api_key = self.create({
            'name': name,
            'key_hash': key_hash,
            'user_id': user_id,
            'expiry_date': expiry_date,
            'rate_limit_tier': rate_limit_tier,
        })
        
        # Return the raw key (only time it's available in plain text)
        return {
            'api_key_id': api_key.id,
            'raw_key': raw_key,
            'key_preview': api_key.key_preview,
            'expiry_date': expiry_date,
        }

    @api.model
    def validate_api_key(self, raw_key, request_ip=None):
        """Validate an API key and return associated user"""
        if not raw_key:
            return False, "API key required"
        
        # Hash the provided key
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        
        # Find matching API key
        api_key = self.search([
            ('key_hash', '=', key_hash),
            ('is_active', '=', True),
        ], limit=1)
        
        if not api_key:
            return False, "Invalid API key"
        
        # Check expiry
        if api_key.expiry_date and api_key.expiry_date < fields.Datetime.now():
            return False, "API key expired"
        
        # Check IP whitelist
        if api_key.ip_whitelist and request_ip:
            allowed_ips = [ip.strip() for ip in api_key.ip_whitelist.split(',')]
            if request_ip not in allowed_ips:
                return False, "IP address not allowed"
        
        # Check rate limiting
        if not self._check_rate_limit(api_key):
            return False, "Rate limit exceeded"
        
        # Update usage statistics
        api_key.sudo().write({
            'last_used': fields.Datetime.now(),
            'usage_count': api_key.usage_count + 1,
        })
        
        return api_key.user_id, "Valid"

    def _check_rate_limit(self, api_key):
        """Check if API key has exceeded rate limit"""
        if api_key.rate_limit_tier == 'unlimited':
            return True
        
        # Define rate limits
        limits = {
            'basic': 100,
            'premium': 1000,
        }
        
        limit = limits.get(api_key.rate_limit_tier, 100)
        
        # Count requests in the last hour
        one_hour_ago = fields.Datetime.now() - timedelta(hours=1)
        recent_requests = self.env['api.request.log'].search_count([
            ('api_key_id', '=', api_key.id),
            ('request_time', '>=', one_hour_ago),
        ])
        
        return recent_requests < limit

    def action_revoke(self):
        """Revoke API key"""
        self.is_active = False

    def action_regenerate(self):
        """Regenerate API key"""
        result = self.generate_api_key(
            self.user_id.id,
            self.name,
            rate_limit_tier=self.rate_limit_tier
        )
        self.key_hash = hashlib.sha256(result['raw_key'].encode()).hexdigest()
        return {
            'type': 'ir.actions.act_window',
            'name': 'New API Key Generated',
            'res_model': 'api.key.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_api_key': result['raw_key'],
                'default_key_preview': self.key_preview,
            }
        } 