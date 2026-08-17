from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    short_code = fields.Char('Short Code')
    service_booking = fields.Boolean('Service Booking', default=False)
    trainer_booking = fields.Boolean('Trainer Booking', default=False)
    therapist_name_display = fields.Char(string='Therapist Display', compute='_compute_therapist_name_display',
                                         readonly=True)
    barcode = fields.Char(string="Staff ID", help="ID used for employee identification.", groups="base.group_user",
                          copy=False)

    instructor_base_fee = fields.Monetary(
        string='Instructor Base Fee (per session)',
        default=0.0,
        currency_field='currency_id',
        help='Base instructor fee used by the Instructor Fee Report (from class.schedule).'
    )

    @api.constrains('short_code')
    def _check_short_code_unique(self):
        """Enforce unique short_code on create/write only; existing data is not touched until saved."""
        for rec in self:
            if not rec.short_code:
                continue
            other = self.sudo().search([
                ('short_code', '=', rec.short_code.strip()),
                ('id', '!=', rec.id),
            ], limit=1)
            if other:
                raise ValidationError(
                    _('Short Code must be unique. Another employee already uses "%s".') % rec.short_code
                )

    @api.model
    def get_therapist_list(self):
        current_company = self.env.company.id
        domain = [
            ('company_id', '=', current_company),
            ('job_id', '!=', False),
            '|',
            ('job_id.is_therapist', '=', True),
            ('job_id.is_body_therapist', '=', True),
        ]
        employees = self.search(domain)
        return [{
            'id': emp.id,
            'therapist_name_display': emp.therapist_name_display or emp.name
        } for emp in employees]

    @api.depends('short_code', 'barcode')
    def _compute_therapist_name_display(self):
        for record in self:
            short_code = record.short_code or ''
            barcode = record.barcode or ''
            if not short_code and not barcode:
                record.therapist_name_display = record.name
            else:
                record.therapist_name_display = f"{short_code}\n{barcode}".strip()

    def name_get(self):
        res = []
        for rec in self:
            display_name = rec.short_code or ''
            # CLient don`t want to show HQ in the employee name 
            if rec.company_id and rec.company_id.company_registry and rec.company_id.company_registry != 'HQ':
                display_name = f'{display_name}, {rec.company_id.company_registry}' if display_name else rec.company_id.company_registry
            res.append((rec.id, display_name or rec.name))
        return res

    def _check_amore_create_user_access(self):
        if not self.env.user.has_group('am_master.group_admin'):
            raise AccessError(_('Only Amore Administrator can create users from employees.'))

    def _action_open_employee_user(self, user):
        return {
            'type': 'ir.actions.act_window',
            'name': _('User'),
            'res_model': 'res.users',
            'view_mode': 'form',
            'views': [(self.env.ref('base.view_users_form').id, 'form')],
            'res_id': user.id,
            'target': 'current',
        }

    def _prepare_user_from_employee_template_values(self, partner):
        self.ensure_one()
        return {
            'name': self.name,
            'login': self.barcode,
            'password': self.barcode,
            'active': True,
            'partner_id': partner.id,
            'company_id': self.company_id.id,
            'company_ids': [(6, 0, [self.company_id.id])],
        }

    def _create_user_from_job_template(self):
        self.ensure_one()

        if self.user_id:
            return self.user_id
        if not self.barcode:
            raise UserError(_('Please set Staff ID before creating a user for %s.') % self.name)
        if not self.company_id:
            raise UserError(_('Please set Company before creating a user for %s.') % self.name)
        if not self.job_id:
            raise UserError(_('Please set Job Position before creating a user for %s.') % self.name)
        template = self.job_id.with_context(active_test=False).user_template_id
        if not template:
            raise UserError(_('Please set an inactive User Template on job position "%s".') % self.job_id.name)
        if template.active:
            raise UserError(_('The User Template on job position "%s" must be inactive.') % self.job_id.name)

        existing = self.env['res.users'].sudo().with_context(active_test=False).search(
            [('login', '=', self.barcode)],
            limit=1,
        )
        if existing:
            raise UserError(_('A user with login "%s" already exists.') % self.barcode)

        partner = self.env['res.partner'].sudo().create({
            'name': self.name,
            'company_id': self.company_id.id,
        })
        user = template.sudo().copy(self._prepare_user_from_employee_template_values(partner))
        self.sudo().write({'user_id': user.id})
        return user

    def action_create_user_from_employee(self):
        self._check_amore_create_user_access()

        if len(self) == 1:
            user = self.user_id or self._create_user_from_job_template()
            return self._action_open_employee_user(user)

        created = self.env['res.users']
        existing = self.env['res.users']
        failed = []
        for employee in self:
            try:
                if employee.user_id:
                    existing |= employee.user_id
                    continue
                created |= employee._create_user_from_job_template()
            except (UserError, ValidationError, AccessError) as error:
                failed.append('%s: %s' % (employee.name, error.args[0] if error.args else error))

        message = _('Created: %(created)s | Already linked: %(existing)s | Failed: %(failed)s') % {
            'created': len(created),
            'existing': len(existing),
            'failed': len(failed),
        }
        if failed:
            message += '\n' + '\n'.join(failed[:5])
            if len(failed) > 5:
                message += _('\n... and %s more.') % (len(failed) - 5)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Create Users'),
                'message': message,
                'type': 'warning' if failed else 'success',
                'sticky': bool(failed),
            },
        }


class HrEmployeePublic(models.Model):
    _inherit = 'hr.employee.public'

    short_code = fields.Char('Short Code')
    service_booking = fields.Boolean('Service Booking', readonly=True)
    trainer_booking = fields.Boolean('Trainer Booking', readonly=True)
    therapist_name_display = fields.Char(string='Therapist Display', compute='_compute_therapist_name_display',
                                         compute_sudo=True, readonly=True)
    barcode = fields.Char('Staff ID', readonly=True)
    # Same table as hr.employee; must exist here so limited users can read employees without
    # hr.employee._read failing when prefetch touches Monetary columns (see hr.employee docstring).
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True,
    )
    instructor_base_fee = fields.Monetary(
        string='Instructor Base Fee (per session)',
        currency_field='currency_id',
        readonly=True,
    )
