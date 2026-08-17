from odoo import api, fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    mobile_api_key = fields.Char(
        string='Mobile API Key',
        config_parameter='am_mobile_api.api_key',
        help='API key for mobile application authentication'
    )

    mobile_api_member_rate_limit_enabled = fields.Boolean(
        string='Enable Member Rate Limit',
        config_parameter='am_mobile_api.member_rate_limit_enabled',
        default=False,
        help='Apply per-member request throttling for Mobile API endpoints when member identifier is present.'
    )

    mobile_api_member_rate_limit_requests = fields.Integer(
        string='Max Requests per Window',
        config_parameter='am_mobile_api.member_rate_limit_requests',
        default=5,
        help='Maximum requests allowed per member in each window.'
    )

    mobile_api_member_rate_limit_window_seconds = fields.Integer(
        string='Window (seconds)',
        config_parameter='am_mobile_api.member_rate_limit_window_seconds',
        default=1,
        help='Rate limit window duration in seconds.'
    )

    mobile_api_member_rate_limit_retry_seconds = fields.Integer(
        string='Retry Delay (seconds)',
        config_parameter='am_mobile_api.member_rate_limit_retry_seconds',
        default=3,
        help='Cooldown period returned in API response when limit is exceeded.'
    )

    mobile_api_terminal_id = fields.Many2one(
        'am.pos.terminal',
        string='Mobile API Default Terminal',
        domain="[('active', '=', True), ('company_id', '=', False)]",
        config_parameter='am_mobile_api.mobile_api_terminal_id',
        help='Fallback terminal for orders created via am_mobile_api.',
    )

    mobile_api_default_payment_journal_id = fields.Many2one(
        'account.journal',
        string='Mobile API Default Payment Journal',
        related='company_id.mobile_api_default_payment_journal_id',
        readonly=False,
        domain="[('type', 'in', ['bank', 'cash']), ('company_id', '=', company_id)]",
        help='Fallback journal used by /amore/api/sales/process-payment when '
             'is_custom_payment is false or omitted.',
    )

    mobile_api_pricing_company_id = fields.Many2one(
        'res.company',
        string='Mobile API Pricing Company',
        config_parameter='am_mobile_api.mobile_api_pricing_company_id',
        help=(
            'Company used by mobile sales APIs to compute tax-inclusive '
            'prices when a product is shared and has no company assigned. '
            'Usually this should be the HQ/default company.'
        ),
    )

    mobile_profile_update_url = fields.Char(
        string='Profile Update API URL',
        config_parameter='am_mobile_api.profile_update_url',
        default='https://mapi.aims.amorefitness.com/api/odoo/profile-update',
        help='External API endpoint called after member profile fields are updated in Odoo.',
    )

    mobile_profile_update_auth = fields.Char(
        string='Profile Update Authorization',
        config_parameter='am_mobile_api.profile_update_auth',
        default='Basic 123456',
        help='Authorization header sent to the external profile update API.',
    )

    mobile_profile_update_timeout = fields.Integer(
        string='Profile Update Timeout',
        config_parameter='am_mobile_api.profile_update_timeout',
        default=15,
        help='Timeout in seconds for the external profile update API call.',
    )
