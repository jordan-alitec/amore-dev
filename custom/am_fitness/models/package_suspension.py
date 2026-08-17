# -*- coding: utf-8 -*-

from datetime import datetime, timedelta
from odoo import api, fields, models
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)

SGTZ = 8  # Singapore Timezone offset


class PackageSuspension(models.Model):
    _name = 'package.suspension'
    _description = 'Package Suspension'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_from desc'

    partner_id = fields.Many2one('res.partner', string='Member', tracking=True,
                                 readonly=True, states={'new': [('readonly', False)]})
    service_package_id = fields.Many2one('service.package', string='Service Package', tracking=True)
    suspended_service_package_id = fields.Many2one(
        'service.package', string='Suspended Service Package',
        ondelete='restrict', tracking=True, copy=False,
    )
    state = fields.Selection([
        ('new', 'New'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='new', required=True, tracking=True)
    date_from = fields.Date(string='Date From',
                            readonly=True, states={'new': [('readonly', False)]})
    date_to = fields.Date(string='Date To',
                          readonly=True, states={'new': [('readonly', False)]})
    document_date = fields.Date(string='Date', default=fields.Date.context_today,
                                readonly=True, states={'new': [('readonly', False)]})

    action_ids = fields.One2many('package.suspension.action', 'package_suspension_id', string='Actions')
    sale_count = fields.Integer(string='Sale Orders', compute='_compute_sale_count')

    def _compute_sale_count(self):
        for rec in self:
            rec.sale_count = self.env['sale.order'].search_count([('suspension_id', '=', rec.id)])

    def button_create_sale_order(self):
        self.ensure_one()
        if not self.date_from or self.date_from < fields.Date.today():
            raise UserError("Sale orders can only be created for future suspension periods.")
        if not self.date_to:
            raise UserError("Please set a suspension end date.")

        # Execute and confirm the suspension immediately
        self._execute_suspension(test_mode=False)
        self.state = 'done'

        sale = self.env['sale.order'].create({
            'partner_id': self.partner_id.id,
            'suspension_id': self.id,
        })
        sale.add_suspension_line(self.date_from, self.date_to)

        return {
            'type': 'ir.actions.act_window',
            'name': 'Suspension Sale Order',
            'view_mode': 'form',
            'res_model': 'sale.order',
            'views': [(self.env.ref('am_sale_ui.view_sale_order_pos_form').id, 'form')],
            'target': 'current',
            'res_id': sale.id,
        }

    def button_done(self):
        self.ensure_one()
        draft_sale_count = self.env['sale.order'].search_count([
            ('suspension_id', '=', self.id),
            ('state', '=', 'draft'),
        ])
        if not draft_sale_count:
            view = self.env.ref('am_fitness.view_wiz_confirm_suspension_no_fee')
            return {
                'type': 'ir.actions.act_window',
                'name': 'Confirm Suspension',
                'res_model': 'wiz.confirm.suspension.no.fee',
                'view_mode': 'form',
                'views': [(view.id, 'form')],
                'view_id': view.id,
                'target': 'new',
                'context': {'default_package_suspension_id': self.id},
            }
        self._execute_suspension(test_mode=False)
        self.state = 'done'

    def button_cancel(self):
        self.ensure_one()
        if self.state != 'done':
            raise UserError('Only confirmed suspensions can be cancelled.')

        suspension_history = self.env['partner.suspension.history'].search(
            [('package_suspension_id', '=', self.id)]
        )
        suspension_history.write({'state': 'cancelled'})

        for action in self.action_ids.filtered(lambda a: a.state == 'done' and a.action_type == 'extend'):
            note = (
                'Extension reversed because the package suspension was cancelled. '
                f'Suspension period: {self.date_from} to {self.date_to}.'
            )
            action.service_package_id.extend_package(action.date1, note=note)
            action.state = 'cancelled'

        # Set cancelled first to break the cycle before cancelling sale orders
        # (action_cancel on sale.order would otherwise call button_cancel again)
        self.state = 'cancelled'

        sale_orders = self.env['sale.order'].search([
            ('suspension_id', '=', self.id),
            ('state', '!=', 'cancel'),
        ])
        sale_orders.action_cancel()

    def button_show_sale(self):
        self.ensure_one()
        sale_ids = self.env['sale.order'].search([('suspension_id', '=', self.id)])
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Sale Orders',
            'res_model': 'sale.order',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', sale_ids.ids)],
        }
        if len(sale_ids) == 1:
            action.update({'view_mode': 'form', 'res_id': sale_ids.id})
        return action

    def _execute_suspension(self, test_mode=True):
        self.ensure_one()
        if not self.date_from or not self.date_to or self.date_from > self.date_to:
            raise UserError("Please ensure that the suspension start and end dates are correctly set.")
        if not self.partner_id:
            raise UserError("Please set a member.")
        if self.date_from < fields.Date.today():
            raise UserError("The suspension period must start in the future. For past periods, use Package Extension.")

        overlapping = self.partner_id.suspension_history_ids.filtered(
            lambda r: r.state == 'done'
            and not (r.to_date < self.date_from or r.from_date > self.date_to)
        )
        if overlapping:
            raise UserError("There is already an existing suspension overlapping with the selected period.")

        self._verify_no_usage()
        self._verify_no_booking()
        self._execute_future_period_suspension(test_mode=test_mode)

    def _execute_future_period_suspension(self, test_mode=True):
        self.ensure_one()
        current_package = self.partner_id.get_current_gym_package()
        if not current_package:
            raise UserError("No current gym package found for the member. Cannot proceed with future period suspension.")

        missed_duration = (self.date_to - self.date_from).days + 1
        new_extended_date = current_package.extended_date + timedelta(days=missed_duration)

        self.service_package_id = current_package
        self.suspended_service_package_id = False

        message = (
            f"The current package {current_package.id} will be suspended from "
            f"{self.date_from} to {self.date_to}, extending the package until {new_extended_date}."
        )
        self.message_post(body=message)

        if not test_mode:
            note = (
                f'Suspension period: {self.date_from} to {self.date_to}. '
                f'Package extended by {missed_duration} day(s).'
            )
            self.env['package.suspension.action'].create({
                'package_suspension_id': self.id,
                'action_log': note,
                'action_type': 'extend',
                'service_package_id': current_package.id,
                'date1': current_package.extended_date,
                'date2': new_extended_date,
            })
            current_package.extend_package(new_extended_date, note=note)
            self.partner_id.write({'suspension_history_ids': [(0, 0, {
                'from_date': self.date_from,
                'to_date': self.date_to,
                'package_suspension_id': self.id,
            })]})

    def _verify_no_usage(self):
        self.ensure_one()
        count = self.env['package.usage'].search_count([
            ('partner_id', '=', self.partner_id.id),
            ('service_package_id.division', '=', 'fitness'),
            ('state', '=', 'used'),
            ('usage_date', '>=', self.date_from),
            ('usage_date', '<=', self.date_to),
        ])
        if count > 0:
            raise UserError("There are confirmed package usages during the suspension period. Cannot proceed.")

    def _verify_no_booking(self):
        self.ensure_one()
        dt_start = datetime.strptime(self.date_from.strftime('%Y-%m-%d 00:00:00'), '%Y-%m-%d %H:%M:%S') + timedelta(hours=SGTZ)
        dt_end = datetime.strptime(self.date_to.strftime('%Y-%m-%d 23:59:59'), '%Y-%m-%d %H:%M:%S') + timedelta(hours=SGTZ)

        count = self.env['class.booking'].search_count([
            ('partner_id', '=', self.partner_id.id),
            ('class_start_datetime', '>=', dt_start),
            ('class_start_datetime', '<=', dt_end),
            ('state', '!=', 'cancelled'),
        ])
        if count > 0:
            raise UserError("There are confirmed bookings during the suspension period. Cannot proceed.")


class PackageSuspensionAction(models.Model):
    _name = 'package.suspension.action'
    _description = 'Package Suspension Action Log'

    package_suspension_id = fields.Many2one('package.suspension', required=True, ondelete='cascade')
    action_log = fields.Text(string='Action Log')
    action_type = fields.Selection([
        ('suspend', 'Suspension'),
        ('extend', 'Extension'),
    ], string='Action Type', required=True, default='extend')
    service_package_id = fields.Many2one('service.package', string='Service Package')
    date1 = fields.Date(string='Date 1')
    date2 = fields.Date(string='Date 2')
    state = fields.Selection([
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
    ], string='State', default='done')
