from odoo import models, fields, api
from odoo.exceptions import ValidationError, AccessError


class WizPartnerCreate(models.TransientModel):
    _name = 'wiz.partner.create'
    _description = 'Wizard to create a partner'

    name = fields.Char(string='Name', required=True)
    card_name = fields.Char(string='Preferred Name')
    nric_fin = fields.Char(string='NRIC/FIN', required=True)
    birthdate = fields.Date(string='Birthdate', required=True)
    gender = fields.Selection([('m', 'Male'), ('f', 'Female')], string='Gender', default='f')
    is_singaporean = fields.Boolean(string='Singaporean', default=True)
    marital_status = fields.Selection([('single', 'Single'), ('married', 'Married'), ('other', 'Other')], string='Member Marital Status')
    phone = fields.Char(string='Phone')
    mobile = fields.Char(string='Mobile', required=True)
    office_phone = fields.Char(string='Office Phone')
    sms_only = fields.Boolean(string='SMS Only')
    citizenship_country_id = fields.Many2one('res.country', string='Country of Citizenship')
    email = fields.Char(string='Email', required=True)

    def create_partner(self):
        """Create a partner and open the form view."""
        self.ensure_one()
        cap = self.env.ref('am_view_access.cap_member_create', raise_if_not_found=False)
        if cap and not self.env.user.has_group('am_view_access.cap_member_create'):
            raise AccessError('You are not allowed to create members.')
        # Check for duplicate email or mobile
        if self.env['res.partner'].check_email_mobile(email=self.email, mobile=self.mobile):
            raise ValidationError("A member with the same email or mobile already exists.")
        partner = self.env['res.partner'].create({
            'name': self.name,
            'card_name': self.card_name,
            'nric_fin': self.nric_fin,
            'birthdate': self.birthdate,
            'gender': self.gender,
            'is_singaporean': self.is_singaporean,
            'marital_status': self.marital_status,
            'phone': self.phone,
            'mobile': self.mobile,
            'office_phone': self.office_phone,
            'sms_only': self.sms_only,
            'citizenship_country_id': self.citizenship_country_id.id,
            'email': self.email,
        })
        view_id = self.env.ref('am_partner_ui.view_partner_form_ui').id
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'res_id': partner.id,
            'view_mode': 'form',
            'view_id': view_id,
            'views': [(view_id, 'form')],
            'target': 'current',
        }
