from odoo import api, fields, models
import base64
import logging
import requests

_logger = logging.getLogger(__name__)

class ResPartner(models.Model):
    _inherit = 'res.partner'

    profile_picture = fields.Binary('Profile Picture', attachment=True)
    _MOBILE_PROFILE_UPDATE_FIELDS = {
        'name',
        'email',
        'mobile',
        'birthdate',
        'branch_code',
        'gender',
        'emergency_contact',
        'emergency_contact_no',
    }

    def write(self, vals):
        should_sync_profile = (
            not self.env.context.get('skip_mobile_profile_update_sync')
            and bool(self._MOBILE_PROFILE_UPDATE_FIELDS.intersection(vals))
        )
        result = super(ResPartner, self).write(vals)
        if should_sync_profile:
            for partner in self:
                partner._send_mobile_profile_update()
        return result

    def _get_mobile_profile_update_config(self):
        config = self.env['ir.config_parameter'].sudo()
        try:
            timeout = int(config.get_param('am_mobile_api.profile_update_timeout') or 15)
        except (TypeError, ValueError):
            timeout = 15
        return {
            'url': (
                config.get_param('am_mobile_api.profile_update_url')
                or 'https://mapi.aims.amorefitness.com/api/odoo/profile-update'
            ).strip(),
            'auth': (
                config.get_param('am_mobile_api.profile_update_auth')
                or 'Basic 123456'
            ).strip(),
            'timeout': timeout,
        }

    def _get_mobile_profile_update_payload(self):
        self.ensure_one()
        return {
            'membership_id': self.membership,
            'name': self.name,
            'email': self.email,
            'mobile': self.mobile,
            'birthdate': fields.Date.to_string(self.birthdate) if self.birthdate else None,
            'branch_code': self.branch_code,
            'gender': self.gender,
            'emergency_contact': self.emergency_contact,
            'emergency_contact_no': self.emergency_contact_no,
        }

    def _send_mobile_profile_update(self):
        self.ensure_one()
        if not self.membership:
            return False

        config = self._get_mobile_profile_update_config()
        if not config['url'] or not config['auth']:
            _logger.info(
                'Mobile profile update sync skipped for partner %s: missing URL or authorization.',
                self.id,
            )
            return False

        payload = self._get_mobile_profile_update_payload()
        headers = {
            'Authorization': config['auth'],
            'Content-Type': 'application/json',
        }

        try:
            response = requests.post(
                config['url'],
                json=payload,
                headers=headers,
                timeout=max(config['timeout'], 1),
            )
        except requests.RequestException as exc:
            self._log_mobile_profile_update_failure('request error: %s' % exc)
            return False

        if not response.ok:
            self._log_mobile_profile_update_failure(
                'status %s: %s' % (response.status_code, (response.text or '')[:300])
            )
            return False

        return True

    def _log_mobile_profile_update_failure(self, error_message):
        self.ensure_one()
        _logger.warning(
            'Mobile profile update sync failed for partner %s (%s): %s',
            self.id,
            self.membership,
            error_message,
        )
        try:
            self.message_post(
                body='Mobile profile update sync failed: %s' % error_message
            )
        except Exception:
            _logger.debug(
                'Unable to post mobile profile update sync failure on partner %s',
                self.id,
                exc_info=True,
            )
        return False

    def format_member_data(self):
        """Format member data for API response"""
        self.ensure_one()
        return {
            'membership_id': self.membership,
            'name': self.name,
            'email': self.email,
            'mobile': self.mobile,
            'phone': self.phone,
            'birthdate': self.birthdate.strftime('%Y-%m-%d') if self.birthdate else None,
            'gender': self.gender,
            'nric_fin': self.nric_fin,
            'card_name': self.card_name,
            'branch_code': self.branch_code,
            'emergency_contact': self.emergency_contact,
            'emergency_contact_no': self.emergency_contact_no,
            'marital_status': self.marital_status,
            'is_singaporean': self.is_singaporean,
            'country_name': self.country_name,
            'office_phone': self.office_phone,
            'alt_email': self.alt_email,
            'signup_date': self.signup_date.strftime('%Y-%m-%d') if self.signup_date else None,
            'profile_picture': bool(self.profile_picture),  # Just return if picture exists
            # Address
            'street': self.street,
            'street2': self.street2,
            'city': self.city,
            'zip': self.zip,
            'country_id': self.country_id.id if self.country_id else None,
            'country_code': self.country_id.code if self.country_id else None,
            'country_name': self.country_id.name if self.country_id else None,
            'state_id': self.state_id.id if self.state_id else None,
            'state_code': self.state_id.code if self.state_id else None,
            'state_name': self.state_id.name if self.state_id else None,
        }

    @api.model
    def api_create_member(self, vals):
        """Create member from API data with minimal required fields"""
        # Validate required fields
        required_fields = ['name', 'mobile', 'birthdate', 'branch_code']
        for field in required_fields:
            if not vals.get(field):
                raise ValueError(f"Missing required field: {field}")


        # Search for company registry to check whether the branch code exists
        company = self.env['res.company'].sudo().search([('company_registry', '=', vals.get('branch_code'))], limit=1)
        if not company:
            raise ValueError(f"Invalid branch_code: {vals.get('branch_code')}")
        

        # Check existing email/mobile
        email = vals.get('email')
        mobile = vals.get('mobile')
        partner_by_email = False
        if email:
            partner_by_email = self.search([('email', '=', email)], limit=1)
        partner_by_mobile = self.search([('mobile', '=', mobile)], limit=1)

        # If both email and mobile match the same existing partner, link/return it.
        if partner_by_email and partner_by_mobile and partner_by_email.id == partner_by_mobile.id:
            return partner_by_email

        # If only one matches, or both match but on different partners, block creation.
        if partner_by_email or partner_by_mobile:
            raise ValueError("Email or mobile number already exists")

        # Format name
        vals['name'] = vals.get('name').strip().upper()
        vals['card_name'] = vals.get('name')  # Use same name for card_name

        # Optional referral: introducer identified by res.partner.membership (API: membership_id)
        referral_payload = vals.pop('referral', None)
        introducer_code = None
        if referral_payload is not None and referral_payload != '':
            if isinstance(referral_payload, dict):
                introducer_code = (referral_payload.get('membership_id') or '').strip() or None
            elif isinstance(referral_payload, str):
                introducer_code = referral_payload.strip() or None
            else:
                raise ValueError('Invalid referral format; use a string or {"membership_id": "..."}')
        if introducer_code:
            introducer = self.search([('membership', '=', introducer_code)], limit=1)
            if not introducer:
                raise ValueError('Invalid referral: no member found with that membership_id')
            vals['introducer_id'] = introducer.id

        # Set member flags
        vals['is_member'] = True
        vals['customer_rank'] = 1
        vals['home_branch_code'] = vals.get('branch_code') # Set home branch same as branch code
        vals['is_singaporean'] = True
        # Create member
        try:
            return self.create(vals)
        except Exception as e:
            _logger.error("Failed to create member: %s", str(e))
            raise ValueError("Failed to create member")

    def api_update_profile(self, vals):
        """Update member profile from API data.

        Address: pass street, street2, city, zip as-is.
        Country: pass country_id (Odoo ID), country_code (ISO 2-letter, e.g. SG, US), or country_name.
        State: pass state_id (Odoo ID), state_code (state code within the country), or state_name.
        When using state_code, country must be set (via country_id/country_code in same payload or existing).
        """
        self.ensure_one()
        
        # Fields that can be updated via API (direct write)
        allowed_fields = {
            'name', 'email', 'mobile', 'birthdate', 'gender', 'emergency_contact',
            'emergency_contact_no', 'marital_status', 'is_singaporean', 'country_name',
            'office_phone', 'alt_email', 'card_name', 'nric_fin',
            'street', 'street2', 'city', 'zip', 'country_id', 'state_id'
        }

        # Filter out fields that are not allowed (exclude code-based keys; we resolve them below)
        update_vals = {k: v for k, v in vals.items() if k in allowed_fields}

        # Resolve country from country_code/country_name if provided.
        country_id = update_vals.get('country_id') or (self.country_id.id if self.country_id else None)
        if 'country_code' in vals and vals['country_code']:
            code = (vals['country_code'] or '').strip().upper()
            country = self.env['res.country'].sudo().search([('code', '=', code)], limit=1)
            if not country:
                raise ValueError("Invalid or unknown country code: %s" % vals['country_code'])
            update_vals['country_id'] = country.id
            country_id = country.id
        elif 'country_name' in vals and vals['country_name']:
            country_name = (vals['country_name'] or '').strip()
            country = self.env['res.country'].sudo().search([('name', '=ilike', country_name)], limit=1)
            if not country:
                raise ValueError("Invalid or unknown country name: %s" % vals['country_name'])
            update_vals['country_id'] = country.id
            country_id = country.id

        # Resolve state from state_code within country (state belongs to country)
        if 'state_code' in vals and vals['state_code'] is not None:
            state_code = (vals['state_code'] or '').strip()
            if not country_id:
                raise ValueError("Country must be set (country_id or country_code) when using state_code")
            state = self.env['res.country.state'].sudo().search([
                ('country_id', '=', country_id),
                ('code', '=', state_code)
            ], limit=1)
            if not state:
                raise ValueError("Invalid or unknown state code '%s' for the given country" % state_code)
            update_vals['state_id'] = state.id
        elif vals.get('state_id') is not None and not ('state_code' in vals):
            # Allow direct state_id; ensure it belongs to selected country if we have one
            if country_id:
                state = self.env['res.country.state'].sudo().browse(vals['state_id'])
                if state.exists() and state.country_id.id != country_id:
                    raise ValueError("State does not belong to the selected country")
            update_vals['state_id'] = vals['state_id']
        elif vals.get('state_name'):
            if not country_id:
                raise ValueError("Country must be set (country_id, country_code, or country_name) when using state_name")
            state_name = (vals['state_name'] or '').strip()
            state = self.env['res.country.state'].sudo().search([
                ('country_id', '=', country_id),
                ('name', '=ilike', state_name)
            ], limit=1)
            if not state:
                raise ValueError("Invalid or unknown state name '%s' for the given country" % state_name)
            update_vals['state_id'] = state.id

        if 'country_id' in update_vals and 'state_id' not in update_vals and self.state_id:
            if self.state_id.country_id.id != update_vals['country_id']:
                update_vals['state_id'] = False

        if 'name' in update_vals:
            update_vals['name'] = update_vals['name'].strip().upper()

        # Check email/mobile uniqueness if being updated
        if 'email' in update_vals or 'mobile' in update_vals:
            domain = []
            if 'email' in update_vals:
                domain.append(('email', '=', update_vals['email']))
            if 'mobile' in update_vals:
                domain.append(('mobile', '=', update_vals['mobile']))
            domain = ['|'] * (len(domain) - 1) + domain + [('id', '!=', self.id)]
            if self.search(domain, limit=1):
                raise ValueError("Email or mobile number already exists")

        return self.write(update_vals)

    def api_update_profile_picture(self, picture_data):
        """Update member profile picture from API data"""
        self.ensure_one()
        
        if not picture_data:
            raise ValueError("No picture data provided")

        try:
            # Remove data URI prefix if present
            if picture_data.startswith('data:image/'):
                picture_data = picture_data.split('base64,')[1]

            # Validate and decode base64
            image_data = base64.b64decode(picture_data)
            
            # Update profile picture
            return self.write({'image_1920': picture_data})
            
        except Exception as e:
            _logger.error("Failed to update profile picture: %s", str(e))
            raise ValueError("Invalid image data format")
