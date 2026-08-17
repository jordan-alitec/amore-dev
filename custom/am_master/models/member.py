import re
from odoo.osv import expression
from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from dateutil.relativedelta import relativedelta
import datetime
import logging

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    membership_ids = fields.One2many('membership.membership', 'partner_id', 'Membership Cards')
    birthdate = fields.Date('Birthdate')
    # membership_no = fields.Integer('Membership ID')
    branch_code = fields.Char('Branch Code')
    membership = fields.Char('Membership ID')
    card_name = fields.Char('Preferred Name', help='Short form of the name')
    nric_fin = fields.Char('NRIC/FIN')
    nric_short = fields.Char('NRIC', compute='_compute_nric_short')
    is_singaporean = fields.Boolean('Singaporean', default=True)
    country_name = fields.Char('Country Name (deprecated)', help='Country of Citizenship')
    citizenship_country_id = fields.Many2one('res.country', 'Country of Citizenship')

    is_member = fields.Boolean('Member', compute='_compute_is_member',search='_search_is_member')
    is_air_crew = fields.Boolean('Air Crew - deprecated', help='deprecated - this field will be removed')
    office_phone = fields.Char('Office Phone')
    alt_email = fields.Char('Alternate Email')
    signup_date = fields.Date('Signup Date', default=fields.Date.today)
    package_last_purchase_date = fields.Date('Package Last Purchase', help='Date of the last purchase of a package')
    introducer_id = fields.Many2one('res.partner', 'Introducer')
    emergency_contact = fields.Char('Emergency Contact')
    emergency_contact_no = fields.Char('Emergency Contact No')
    gender = fields.Selection([('m', 'Male'),
                               ('f', 'Female')], string='Gender', default="f")
    marital_status = fields.Selection([('single', 'Single'),
                                       ('married', 'Married'),
                                       ('other', 'Other')], string='Marital Status')
    home_branch_code = fields.Char('Home Branch Code')
    sms_only = fields.Boolean('SMS only')
    has_spa_insurance = fields.Boolean('Spa Insurance')

    @api.constrains('birthdate')
    def _check_birthdate_minimum_age(self):
        today = fields.Date.context_today(self)
        minimum_birthdate = today - relativedelta(years=11)
        for partner in self:
            if partner.birthdate and partner.birthdate > minimum_birthdate:
                raise ValidationError('Date of birth must be at least 12 years old.')

    @api.model
    def _member_package_states(self):
        return ['new', 'valid', 'extended']

    @api.model
    def _priced_member_package_domain(self):
        return [
            ('state', 'in', self._member_package_states()),
            ('tendered_amount', '>', 0),
        ]

    def _search_is_member(self, operator, value):
        if operator not in ('=', '!='):
            raise ValueError('Unsupported operator for is_member')

        service_packages = self.env['service.package'].search(self._priced_member_package_domain())
        service_partners = service_packages.mapped('partner_id') | service_packages.mapped('shared_partner_ids')

        credit_packages = self.env['credit.package'].search(self._priced_member_package_domain())
        credit_partners = credit_packages.mapped('partner_id') | credit_packages.mapped('shared_partner_ids')

        member_partner_ids = (service_partners | credit_partners).ids

        if (operator == '=' and value) or (operator == '!=' and not value):
            return [('id', 'in', member_partner_ids)]
        else:
            return [('id', 'not in', member_partner_ids)]

    def _compute_is_member(self):
        """
        Compute is_member based on whether partner has service_package or credit_package
        with state in ['new', 'valid', 'extended'] and a stored package amount > 0.
        """
        for rec in self:
            service_package_domain = [
                '|',
                ('partner_id', '=', rec.id),
                ('shared_partner_ids', 'in', [rec.id]),
                *rec._priced_member_package_domain(),
            ]
            service_packages = self.env['service.package'].search(service_package_domain, limit=1)

            credit_package_domain = [
                '|',
                ('partner_id', '=', rec.id),
                ('shared_partner_ids', 'in', [rec.id]),
                *rec._priced_member_package_domain(),
            ]
            credit_packages = self.env['credit.package'].search(credit_package_domain, limit=1)

            rec.is_member = bool(service_packages or credit_packages)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('membership'):
                seq = self.env['ir.sequence'].next_by_code('amore.membership')
                if not vals.get('branch_code'):
                    company_id = self.env.company
                    code = company_id.company_registry or 'NMC'
                    vals['membership'] = f'{code}{seq}'
                    vals['branch_code'] = company_id.company_registry or 'NMC'
                    vals['home_branch_code'] = company_id.company_registry or 'NMC'
                else:
                    vals['membership'] = f"{vals.get('branch_code')}{seq}"
        return super(ResPartner, self).create(vals_list)

    @api.onchange('name')
    def update_partner_info(self):

        name = self.name
        if name:
            name = name.strip().upper()
            self.name = name

        if not self.card_name:
            self.card_name = self.name

        if self.env.company.company_registry:
            company_code = self.env.company.company_registry
            if not self.branch_code:
                self.branch_code = company_code
            if not self.home_branch_code:
                self.home_branch_code = company_code

    def button_update_nric(self):
        self.ensure_one()
        wiz_id = self.env['wiz.update.nric'].create({'partner_id': self.id})
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Update NRIC/FIN',
            'view_mode': 'form',
            'res_model': 'wiz.update.nric',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id,
        }
        return action


    @api.depends('nric_fin')
    def _compute_nric_short(self):
        for rec in self:
            if rec.nric_fin:
                rec.nric_short = f'***{rec.nric_fin[-4:]}'
            else:
                rec.nric_short = False

    def name_get(self):
        res = []
        with_membership = self.env.context.get('with_membership', False)
        if not with_membership:
            return super(ResPartner, self).name_get()
        else:
            for rec in self:
                if rec.membership:
                    res.append((rec.id, f'{rec.name} ({rec.membership})')
                               )
                else:
                    res.append((rec.id, rec.name))
            return res

    @api.depends('is_company', 'name', 'parent_id.display_name', 'type', 'company_name', 'commercial_company_name', 'membership')
    def _compute_display_name(self):
        super(ResPartner, self)._compute_display_name()
        for rec in self:
            if not rec.is_company and rec.membership:
                rec.display_name = f'{rec.name} ({rec.membership})'

    @api.model
    def _name_search(self, name, args=None, operator='ilike', limit=100, name_get_uid=None):
        if not args:
            args = []
        if name:
            positive_operators = ['=', 'ilike', '=ilike', 'like', '=like']
            partner_ids = []
            if operator in positive_operators:
                partner_ids = list(
                    self._search([('membership', '=', name)] + args, limit=limit, access_rights_uid=name_get_uid))

            if not partner_ids and operator not in expression.NEGATIVE_TERM_OPERATORS:
                # Do not merge the 2 next lines into one single search, SQL search performance would be abysmal
                # on a database with thousands of matching products, due to the huge merge+unique needed for the
                # OR operator (and given the fact that the 'name' lookup results come from the ir.translation table
                # Performing a quick memory merge of ids in Python will give much better performance
                partner_ids = list(self._search(args + [('membership', operator, name)], limit=limit))
                if not limit or len(partner_ids) < limit:
                    # we may underrun the limit because of dupes in the results, that's fine
                    limit2 = (limit - len(partner_ids)) if limit else False
                    partner2_ids = self._search(args + [('name', operator, name), ('id', 'not in', partner_ids)],
                                                limit=limit2, access_rights_uid=name_get_uid)
                    partner_ids.extend(partner2_ids)
            elif not partner_ids and operator in expression.NEGATIVE_TERM_OPERATORS:
                domain = expression.OR([
                    ['&', ('membership', operator, name), ('name', operator, name)],
                    ['&', ('membership', '=', False), ('name', operator, name)],
                ])
                domain = expression.AND([args, domain])
                partner_ids = list(self._search(domain, limit=limit, access_rights_uid=name_get_uid))
            if not partner_ids and operator in positive_operators:
                ptrn = re.compile(r'(\[(.*?)\])')
                res = ptrn.search(name)
                if res:
                    partner_ids = list(self._search([('membership', '=', res.group(2))] + args, limit=limit,
                                                    access_rights_uid=name_get_uid))
        else:
            partner_ids = self._search(args, limit=limit, access_rights_uid=name_get_uid)

        return partner_ids

    def check_member_availability(self, start_datetime, end_datetime, **kwargs):
        '''
        Check if the member is available at the given time
        Over here is always true as this is just the base module
        Logic of checking is based on the relevant module (ex. Fitness, Personal Trainer, etc.)
        '''
        return True

    @api.model
    def _is_member_activity_conflict(
        self,
        existing_start,
        existing_end,
        requested_start,
        requested_end,
        existing_company=False,
        target_company=False,
    ):
        """Block strict overlaps always; exact handoff only across branches."""
        if not existing_start or not existing_end or not requested_start or not requested_end:
            return False

        if isinstance(existing_start, str):
            existing_start = fields.Datetime.from_string(existing_start)
        if isinstance(existing_end, str):
            existing_end = fields.Datetime.from_string(existing_end)
        if isinstance(requested_start, str):
            requested_start = fields.Datetime.from_string(requested_start)
        if isinstance(requested_end, str):
            requested_end = fields.Datetime.from_string(requested_end)

        # True time overlap always blocks, including same branch.
        if existing_start < requested_end and existing_end > requested_start:
            return True

        # Back-to-back exact handoff blocks only when branches differ.
        if existing_end == requested_start:
            if isinstance(existing_company, int):
                existing_company = self.env['res.company'].browse(existing_company)
            if isinstance(target_company, int):
                target_company = self.env['res.company'].browse(target_company)
            return bool(
                existing_company
                and target_company
                and existing_company.id != target_company.id
            )

        return False

    def _get_member_activity_conflict(self, start_datetime, end_datetime, **kwargs):
        """Return the first conflicting class/PT booking for the member, if any."""
        self.ensure_one()
        if not start_datetime or not end_datetime:
            return False

        if isinstance(start_datetime, str):
            start_datetime = fields.Datetime.from_string(start_datetime)
        if isinstance(end_datetime, str):
            end_datetime = fields.Datetime.from_string(end_datetime)

        exclude_model = kwargs.get('exclude_model')
        exclude_id = kwargs.get('exclude_id')
        target_company = kwargs.get('target_company')
        conflicts = []

        if 'class.booking' in self.env:
            class_domain = [
                ('partner_id', '=', self.id),
                ('state', 'in', ['booked', 'show_up', 'attended', 'forfeited']),
                ('class_start_datetime', '<', end_datetime),
                ('class_end_datetime', '>=', start_datetime),
            ]
            if exclude_model == 'class.booking' and exclude_id:
                class_domain.append(('id', '!=', exclude_id))
            class_conflicts = self.env['class.booking'].sudo().search(
                class_domain,
                order='class_end_datetime asc, id asc',
            )
            for class_conflict in class_conflicts:
                if self._is_member_activity_conflict(
                    class_conflict.class_start_datetime,
                    class_conflict.class_end_datetime,
                    start_datetime,
                    end_datetime,
                    existing_company=class_conflict.company_id,
                    target_company=target_company,
                ):
                    conflicts.append(class_conflict)
                    break

        if 'trainer.booking' in self.env:
            pt_domain = [
                ('partner_id', '=', self.id),
                ('state', 'in', ['book', 'checked_in', 'complete']),
                ('datetime_start', '<', end_datetime),
                ('datetime_end', '>=', start_datetime),
            ]
            if exclude_model == 'trainer.booking' and exclude_id:
                pt_domain.append(('id', '!=', exclude_id))
            pt_conflicts = self.env['trainer.booking'].sudo().search(
                pt_domain,
                order='datetime_end asc, id asc',
            )
            for pt_conflict in pt_conflicts:
                if self._is_member_activity_conflict(
                    pt_conflict.datetime_start,
                    pt_conflict.datetime_end,
                    start_datetime,
                    end_datetime,
                    existing_company=pt_conflict.company_id,
                    target_company=target_company,
                ):
                    conflicts.append(pt_conflict)
                    break

        if not conflicts:
            return False

        return min(
            conflicts,
            key=lambda rec: getattr(rec, 'class_end_datetime', False)
            or getattr(rec, 'datetime_end', False)
            or fields.Datetime.now(),
        )

    def _get_member_activity_conflict_message(self, start_datetime, end_datetime, **kwargs):
        """Return a branch-aware booking conflict message, if any."""
        conflict = self._get_member_activity_conflict(
            start_datetime,
            end_datetime,
            **kwargs,
        )
        if not conflict:
            return False

        target_company = kwargs.get('target_company')
        if isinstance(target_company, int):
            target_company = self.env['res.company'].browse(target_company)

        conflict_company = getattr(conflict, 'company_id', False)
        end_datetime = getattr(conflict, 'class_end_datetime', False) or getattr(conflict, 'datetime_end', False)
        end_text = fields.Datetime.context_timestamp(self, end_datetime).strftime('%d-%m-%Y %I:%M %p')

        if conflict_company and target_company and conflict_company.id != target_company.id:
            branch_text = f'other branch ({conflict_company.name})'
        elif conflict_company:
            branch_text = conflict_company.name
        else:
            branch_text = 'another branch'

        return f'Member already has other booking at {branch_text} ending at {end_text}.'

    @api.model
    def check_email_mobile(self, email=None, mobile=None):
        """Return True if any existing partner shares the given email or mobile."""
        domain = []
        if email:
            domain.append(('email', '=', email))
        if mobile:
            domain.append(('mobile', '=', mobile))
        if not domain:
            return False
        return bool(self.search_count(['|'] + domain if len(domain) == 2 else domain))


class Membership(models.Model):
    _name = 'membership.membership'
    _description = 'Membership Card'
    _order = 'create_date desc'

    partner_id = fields.Many2one('res.partner', 'Member')
    name = fields.Char('Membership No')
    note = fields.Char('Note')
    active = fields.Boolean('Active', default=True)
