# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError

"""
Wizard to update member information
"""
class WizMemberUpdate(models.TransientModel):
    _name = 'wiz.member.update'
    _description = 'Member Update Wizard'

    partner_id = fields.Many2one('res.partner', string='Partner', readonly=True)
    name = fields.Char('Name')
    card_name = fields.Char('Preferred Name')
    mobile = fields.Char(string='Mobile')
    email = fields.Char(string='Email')
    birthdate = fields.Date(string='Birth Date')
    emergency_contact = fields.Char(string='Emergency Contact')
    emergency_contact_no = fields.Char(string='Emergency Contact No')
    gender = fields.Selection([
        ('m', 'Male'),
        ('f', 'Female'),
    ], string='Gender')
    
    # New requested fields
    sms_only = fields.Boolean(string='SMS Only')
    phone = fields.Char(string='Phone')
    office_phone = fields.Char(string='Office Phone')
    alt_email = fields.Char(string='Alternate Email')
    
    home_branch_code = fields.Char(string='Branch')
    has_spa_insurance = fields.Boolean(string='Spa Insurance')

    introducer_id = fields.Many2one('res.partner', string='Introducer')
    shared_partner_ids = fields.Many2many(
        'res.partner',
        string='Friends & Family',
        domain=[('customer_rank', '>', 0), ('is_company', '=', False)],
    )

    # Address fields
    street = fields.Char()
    street2 = fields.Char()
    zip = fields.Char(change_default=True)
    city = fields.Char()
    state_id = fields.Many2one("res.country.state", string='State', ondelete='restrict', domain="[('country_id', '=?', country_id)]")
    country_id = fields.Many2one('res.country', string='Country', ondelete='restrict')
    is_singaporean = fields.Boolean(string='Singaporean')
    citizenship_country_id = fields.Many2one('res.country', string='Country of Citizenship', ondelete='restrict')

    @api.model
    def default_get(self, fields):
        res = super(WizMemberUpdate, self).default_get(fields)
        
        # Get the partner from context
        active_id = self.env.context.get('active_id')
        if active_id:
            partner = self.env['res.partner'].browse(active_id)
            res.update({
                'partner_id': partner.id,
                'name': partner.name,
                'card_name': partner.card_name if hasattr(partner, 'card_name') else False,
                'mobile': partner.mobile,
                'email': partner.email,
                'birthdate': partner.birthdate if hasattr(partner, 'birthdate') else False,
                'emergency_contact': partner.emergency_contact if hasattr(partner, 'emergency_contact') else False,
                'emergency_contact_no': partner.emergency_contact_no if hasattr(partner, 'emergency_contact_no') else False,
                'gender': partner.gender if hasattr(partner, 'gender') else False,
                'sms_only': partner.sms_only if hasattr(partner, 'sms_only') else False,
                'phone': partner.phone,
                'office_phone': partner.office_phone if hasattr(partner, 'office_phone') else False,
                'alt_email': partner.alt_email if hasattr(partner, 'alt_email') else False,
                'home_branch_code': partner.home_branch_code,
                'has_spa_insurance': partner.has_spa_insurance if hasattr(partner, 'has_spa_insurance') else False,
                'street': partner.street,
                'street2': partner.street2,
                'zip': partner.zip,
                'city': partner.city,
                'state_id': partner.state_id.id,
                'country_id': partner.country_id.id,
                'is_singaporean': partner.is_singaporean if hasattr(partner, 'is_singaporean') else False,
                'citizenship_country_id': partner.citizenship_country_id.id if hasattr(partner, 'citizenship_country_id') and partner.citizenship_country_id else False,
                'introducer_id': partner.introducer_id.id if hasattr(partner, 'introducer_id') and partner.introducer_id else False,
                'shared_partner_ids': [(6, 0, partner.shared_partner_ids.ids)] if hasattr(partner, 'shared_partner_ids') else False,
            })
        
        return res

    def action_confirm(self):
        """Update the partner with the wizard values"""
        self.ensure_one()
        
        if not self.partner_id:
            raise UserError("No partner selected.")
        
        # Update partner fields
        update_vals = {
            'name': self.name,
            'mobile': self.mobile,
            'email': self.email,
            'phone': self.phone,
            'street': self.street,
            'street2': self.street2,
            'zip': self.zip,
            'city': self.city,
            'state_id': self.state_id.id,
            'country_id': self.country_id.id,
            'home_branch_code': self.home_branch_code,
        }
        
        # Only update fields that exist on the partner model
        if hasattr(self.partner_id, 'birthdate'):
            update_vals['birthdate'] = self.birthdate
        if hasattr(self.partner_id, 'card_name'):
            update_vals['card_name'] = self.card_name
        if hasattr(self.partner_id, 'emergency_contact'):
            update_vals['emergency_contact'] = self.emergency_contact
        if hasattr(self.partner_id, 'emergency_contact_no'):
            update_vals['emergency_contact_no'] = self.emergency_contact_no
        if hasattr(self.partner_id, 'gender'):
            update_vals['gender'] = self.gender
        if hasattr(self.partner_id, 'sms_only'):
            update_vals['sms_only'] = self.sms_only
        if hasattr(self.partner_id, 'office_phone'):
            update_vals['office_phone'] = self.office_phone
        if hasattr(self.partner_id, 'alt_email'):
            update_vals['alt_email'] = self.alt_email
        if hasattr(self.partner_id, 'card_name'):
            update_vals['card_name'] = self.card_name
        if hasattr(self.partner_id, 'is_singaporean'):
            update_vals['is_singaporean'] = self.is_singaporean
        if hasattr(self.partner_id, 'citizenship_country_id'):
            update_vals['citizenship_country_id'] = self.citizenship_country_id.id if self.citizenship_country_id else False
        if hasattr(self.partner_id, 'introducer_id'):
            update_vals['introducer_id'] = self.introducer_id.id if self.introducer_id else False
        if hasattr(self.partner_id, 'shared_partner_ids'):
            update_vals['shared_partner_ids'] = [(6, 0, self.shared_partner_ids.ids)]
        if hasattr(self.partner_id, 'has_spa_insurance'):
            update_vals['has_spa_insurance'] = self.has_spa_insurance

        self.partner_id.write(update_vals)
        
        # Check context for form view return
        target_view_id = self.env.ref('am_partner_ui.view_partner_form_ui')

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'res_id': self.partner_id.id,
            'view_mode': 'form',
            'view_id': target_view_id.id,
            'views': [(target_view_id.id, 'form')],
            'target': 'current',
        }
