from odoo import models, fields, api
from odoo.osv import expression


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def action_open_partner_view(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(self.env.ref('base.view_partner_form').id, 'form')],
            'target': 'current',
        }

    def action_open_member_view(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(self.env.ref('am_partner_ui.view_partner_form_ui').id, 'form')],
            'target': 'current',
        }

    package_count_active = fields.Integer(string='Active Packages', compute='_compute_package_counts')
    package_count_total = fields.Integer(string='Total Packages', compute='_compute_package_counts')
    wellness_count_active = fields.Integer(string='Active Wellness Packages', compute='_compute_package_counts')
    wellness_count_total = fields.Integer(string='Total Wellness Packages', compute='_compute_package_counts')
    fitness_count_active = fields.Integer(string='Active Fitness Packages', compute='_compute_package_counts')
    fitness_count_total = fields.Integer(string='Total Fitness Packages', compute='_compute_package_counts')
    pt_count_active = fields.Integer(string='Active PT Packages', compute='_compute_package_counts')
    pt_count_total = fields.Integer(string='Total PT Packages', compute='_compute_package_counts')
    wellness_booking_count = fields.Integer(string='Wellness Bookings', compute='_compute_booking_counts')
    fitness_booking_count = fields.Integer(string='Fitness Class Bookings', compute='_compute_booking_counts')
    trainer_booking_count = fields.Integer(string='Trainer Bookings', compute='_compute_booking_counts')
    introducer_display_name = fields.Char(string='Introducer Display', compute='_compute_introducer_display')
    nric_full = fields.Char(string='NRIC/FIN', compute='_compute_nric_full', readonly=True)

    @api.model
    def _search(self, args, offset=0, limit=None, order=None, count=False, access_rights_uid=None):
        if self.env.context.get('am_member_global_search'):
            # Default member list is branch-scoped, but typed search remains global.
            if not args:
                company_registry = self.env.company.company_registry
                args = expression.AND([args or [], [('home_branch_code', '=', company_registry)]])

        return super(ResPartner, self)._search(args, offset=offset, limit=limit, order=order, count=count, access_rights_uid=access_rights_uid)

    @api.model
    def _am_clear_member_company_id(self):
        """Keep member partners branch-scoped without making them company-owned."""
        members = self.sudo().search([
            ('is_company', '=', False),
            ('membership', '!=', False),
            '|',
            ('company_id', '!=', False),
            ('home_branch_code', '=', False),
        ])
        for partner in members:
            vals = {}
            branch_code = partner.home_branch_code or partner.branch_code
            if partner.company_id and partner.company_id.company_registry:
                branch_code = partner.company_id.company_registry
            if not partner.home_branch_code and branch_code:
                vals['home_branch_code'] = branch_code
            if not partner.branch_code and branch_code:
                vals['branch_code'] = branch_code
            if partner.company_id:
                vals['company_id'] = False
            if vals:
                partner.write(vals)
        return True

    def _compute_package_counts(self):
        for rec in self:
            partner_domain = ['|', ('partner_id', '=', rec.id), ('shared_partner_ids', 'in', [rec.id])]
            active_states = ('state', 'in', ['new', 'valid'])

            # Count all packages (service + credit)
            service_active = self.env['service.package'].search_count(partner_domain + [active_states])
            service_total = self.env['service.package'].search_count(partner_domain)
            credit_active = self.env['credit.package'].search_count(partner_domain + [active_states])
            credit_total = self.env['credit.package'].search_count(partner_domain)
            rec.package_count_active = service_active + credit_active
            rec.package_count_total = service_total + credit_total

            # Count wellness packages (service packages with division=wellness + all credit packages)
            wellness_domain = partner_domain + [('division', '=', 'wellness')]
            rec.wellness_count_active = (
                self.env['service.package'].search_count(wellness_domain + [active_states]) +
                credit_active
            )
            rec.wellness_count_total = (
                self.env['service.package'].search_count(wellness_domain) +
                credit_total
            )

            # Count fitness packages (only service packages)
            fitness_domain = partner_domain + [('division', '=', 'fitness')]
            rec.fitness_count_active = self.env['service.package'].search_count(fitness_domain + [active_states])
            rec.fitness_count_total = self.env['service.package'].search_count(fitness_domain)

            # Count PT packages (only service packages)
            pt_domain = partner_domain + [('division', '=', 'pt')]
            rec.pt_count_active = self.env['service.package'].search_count(pt_domain + [active_states])
            rec.pt_count_total = self.env['service.package'].search_count(pt_domain)

    def _compute_booking_counts(self):
        now = fields.Datetime.now()
        for rec in self:
            rec.wellness_booking_count = self.env['service.booking'].search_count([
                ('partner_id', '=', rec.id),
                ('datetime_start', '>', now),
            ])
            rec.fitness_booking_count = self.env['class.booking'].search_count([
                ('partner_id', '=', rec.id),
                ('class_start_datetime', '>', now),
            ])
            rec.trainer_booking_count = self.env['trainer.booking'].search_count([
                ('partner_id', '=', rec.id),
                ('datetime_start', '>', now),
            ])

    @api.depends('introducer_id', 'introducer_id.name', 'introducer_id.membership')
    def _compute_introducer_display(self):
        for rec in self:
            if rec.introducer_id:
                membership = rec.introducer_id.membership or ''
                rec.introducer_display_name = f"{rec.introducer_id.name} ( {membership} )" if membership else rec.introducer_id.name
            else:
                rec.introducer_display_name = False

    @api.depends('nric_fin')
    def _compute_nric_full(self):
        for rec in self:
            rec.nric_full = rec.nric_fin or False

    def open_partner_fitness_package(self):
        self.ensure_one()
        action = self.action_open_packages()
        if action.get('domain'):
            action['domain'] = expression.AND([action['domain'], [('division', '=', 'fitness')]])
        else:
            action['domain'] = [('division', '=', 'fitness')]
        action['create'] = 0
        return action

    def open_partner_wellness_package(self):
        self.ensure_one()
        action = self.action_open_packages()
        wellness_domain = ['|', ('type', '=', 'credit'), ('division', '=', 'wellness')]
        if action.get('domain'):
            action['domain'] = expression.AND([action['domain'], wellness_domain])
        else:
            action['domain'] = wellness_domain
        action['create'] = 0
        return action

    def open_partner_pt_package(self):
        self.ensure_one()
        action = self.action_open_packages()
        if action.get('domain'):
            action['domain'] = expression.AND([action['domain'], [('division', '=', 'pt')]])
        else:
            action['domain'] = [('division', '=', 'pt')]
        action['create'] = 0
        return action

    def show_service_booking(self):
        """Backward-compatible wellness booking action for the custom member form."""
        return self.show_wellness_bookings()

    def show_wellness_bookings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'{self.membership} - Wellness Bookings',
            'res_model': 'service.booking',
            'view_mode': 'tree,form',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('partner_id', '=', self.id)],
            'context': {
                'default_partner_id': self.id,
                'search_default_booking_current': 1,
            },
        }

    def show_fitness_class_bookings(self):
        self.ensure_one()
        now = fields.Datetime.now()
        return {
            'type': 'ir.actions.act_window',
            'name': f'{self.membership} - Fitness Class Bookings',
            'res_model': 'class.booking',
            'view_mode': 'tree,form',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('partner_id', '=', self.id)],
            'context': {
                'default_partner_id': self.id,
                'search_default_booking_upcoming': 1,
                'booking_upcoming_cutoff': fields.Datetime.to_string(now),
            },
        }

    def show_trainer_bookings(self):
        self.ensure_one()
        now = fields.Datetime.now()
        return {
            'type': 'ir.actions.act_window',
            'name': f'{self.membership} - Trainer Bookings',
            'res_model': 'trainer.booking',
            'view_mode': 'tree,form',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('partner_id', '=', self.id)],
            'context': {
                'default_partner_id': self.id,
                'search_default_booking_upcoming': 1,
                'booking_upcoming_cutoff': fields.Datetime.to_string(now),
            },
        }

    def button_new_partner(self):
        return self.env['ir.actions.act_window']._for_xml_id('am_partner_ui.action_wiz_partner_create')

    def button_customer_voice(self):
        self.ensure_one()
        return {
            'name': 'Customer Voice',
            'type': 'ir.actions.act_window',
            'res_model': 'am.customer.voice',
            'view_mode': 'tree,form',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    def button_update_note(self):
        self.ensure_one()
        wizard = self.env['wiz.partner.note.update'].create({
            'partner_id': self.id,
            'comment': self.comment,
        })
        return {
            'name': 'Update Note',
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.partner.note.update',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }

    def action_update_member_info(self):
        """Open the member update wizard"""
        self.ensure_one()

        return {
            'name': 'Update Member Information',
            'type': 'ir.actions.act_window',
            'res_model': 'wiz.member.update',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_partner_id': self.id,
                'active_id': self.id,
            }
        }
