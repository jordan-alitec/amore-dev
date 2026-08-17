import logging

import requests

from odoo import fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

ADMIN_MEMBER_DECLARATION_API_PATH = 'api/odoo/admin-members'


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def action_open_admin_member_declaration(self):
        self.ensure_one()

        if self.declaration_form_signed:
            raise UserError('Declaration form is already signed for this member.')

        missing_labels = []
        if not self.name:
            missing_labels.append('Name')
        if not self.membership:
            missing_labels.append('Membership ID')
        if not self.mobile:
            missing_labels.append('Mobile')
        if not self.birthdate:
            missing_labels.append('Birthdate')
        if not self.branch_code:
            missing_labels.append('Branch Code')
        if missing_labels:
            raise UserError('Please complete these fields first: %s' % ', '.join(missing_labels))

        config = self.env['ir.config_parameter'].sudo()
        api_url = config.amore_mobile_apps_url(ADMIN_MEMBER_DECLARATION_API_PATH)
        api_auth = (config.get_param('amore.admin_member_api_auth') or '').strip()
        timeout = int(config.get_param('amore.admin_member_api_timeout') or 15)

        if not api_url:
            raise UserError('Mobile Admin Panel API URL is not configured in Settings.')
        if not api_auth:
            raise UserError('Mobile Admin Panel API Authorization is not configured in Settings.')

        payload = {
            'membership_id': self.membership,
            'full_name': self.name,
            'email': self.email or '',
            'mobile': self.mobile,
            'birthdate': fields.Date.to_string(self.birthdate),
            'branch_code': self.branch_code,
            'odoo_member_id': str(self.id),
        }
        headers = {
            'Authorization': api_auth,
            'Content-Type': 'application/json',
        }

        try:
            response = requests.post(
                api_url,
                json=payload,
                headers=headers,
                timeout=max(timeout, 1),
            )
        except requests.RequestException as exc:
            _logger.exception('Failed to call Mobile Admin Panel API for partner %s: %s', self.id, exc)
            raise UserError('Unable to reach the Mobile Admin Panel API. Please try again.')

        try:
            response_payload = response.json()
        except ValueError:
            response_payload = {}

        if not response.ok:
            error_message = (
                response_payload.get('error')
                or response_payload.get('message')
                or response.text[:300]
                or 'Unknown API error'
            )
            raise UserError(
                'Mobile Admin Panel API failed with status %s: %s'
                % (response.status_code, error_message)
            )

        declaration = response_payload.get('declaration') or {}
        signing_url = declaration.get('signing_url')
        if not signing_url:
            raise UserError('Mobile Admin Panel API did not return a declaration signing URL.')

        api_member = response_payload.get('member') or {}
        action = response_payload.get('action') or 'returned'
        expires_at = declaration.get('expires_at') or 'n/a'
        member_ref = api_member.get('id') or 'n/a'
        self.message_post(
            body=(
                'Admin declaration signing link generated.<br/>'
                'Action: %s<br/>'
                'External Member ID: %s<br/>'
                'Expires At: %s'
            ) % (action, member_ref, expires_at)
        )

        return {
            'type': 'ir.actions.act_url',
            'url': signing_url,
            'target': 'new',
        }
