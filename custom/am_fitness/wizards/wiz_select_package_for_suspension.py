from odoo import api, fields, models
import datetime
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSelectPackageForSuspension(models.TransientModel):
    _name = 'wiz.select.package.for.suspension'
    _description = 'Wizard to select package for suspension'

    sale_order_id = fields.Many2one('sale.order', string='Sale Order', required=True)
    partner_id = fields.Many2one('res.partner', string='Customer', related='sale_order_id.partner_id', store=True,
                                 readonly=True)
    active_package_id = fields.Many2one('service.package', string='Active Package', readonly=True)

    date_from = fields.Date(string='Suspension From', default=fields.Date.context_today)
    date_to = fields.Date(string='Suspension To')

    number_days = fields.Integer(string='Number of Days')
    past_period = fields.Boolean(string='Past Period', default=False)

    @api.onchange('past_period', 'date_from', 'date_to')
    def enforce_date_constraints(self):
        today = fields.Date.context_today(self)
        if not self.past_period:
            if self.date_from and self.date_from < today:
                self.date_from = today
                self.date_to = today
                self.number_days = 1
                return

            date_from = self.date_from
            if not self.date_from or not self.date_to:
                self.number_days = 0

            elif all([self.date_to, self.date_from]) and self.date_to < self.date_from:
                self.date_to = date_from
                self.number_days = 1

            else:
                self.number_days = (self.date_to - self.date_from).days + 1
        else:
            if self.date_to and self.date_to > today:
                self.date_from = today
                self.date_to = today
                self.number_days = 1

            date_from = self.date_from
            if not self.date_from or not self.date_to:
                self.number_days = 0

            elif all([self.date_to, self.date_from]) and self.date_to < self.date_from:
                self.date_to = date_from
                self.number_days = 1

            else:
                self.number_days = (self.date_to - self.date_from).days + 1


    def suspend_active_package(self):
        """
        Suspend the active package (for future date)
        """
        self.ensure_one()
        if self.number_days <=0:
            raise UserError('Number of suspension days must be greater than zero.')

        sale_id = self.sale_order_id
        vals = {'suspended_package_id': self.active_package_id.id,
                'suspension_date_from': self.date_from,
                'suspension_date_to': self.date_to}

        sale_id.write(vals)
        sale_id.update_stop_add_package()
        sale_id.add_suspension_line(self.date_from, self.date_to)
        return

    def suspend_old_package(self):
        """
        Suspend the selected old package (for past date)
        """
        self.ensure_one()

        # Verify that there is no booking or usage during the suspension period
        domain = [('partner_id', '=', self.partner_id.id),
                  ('state', 'in', ['show_up', 'attended', 'trainer_cancelled']),
                  ('class_start_datetime', '>=', self.date_from), ('class_end_datetime', '<=', self.date_to)]

        booking_count = self.env['class.booking'].search_count(domain)
        if booking_count > 0:
            raise UserError(
                'There are existing class bookings during the suspension period. This period cannot be suspended.')

        # Which package to suspend?
        # Currently active package ?
        if self.active_package_id.start_date <= self.date_from:
            return self.suspend_active_package()

        # Find the past package that covers the suspension period
        domain = [('partner_id', '=', self.partner_id.id),
                  ('state', '=', 'expired'),
                  ('division', '=', 'fitness'), ('qty', '>', 0),
                  '&', ('start_date', '<=', self.date_to),
                  '|', ('expiry_date', '>=', self.date_from), ('extended_date', '>=', self.date_from)]

        past_package_ids = self.env['service.package'].search(domain)
        if len(past_package_ids) > 1:
            raise UserError('Multiple past packages found for the selected suspension period. Please split the suspension into multiple periods.')
        elif len(past_package_ids) == 0:
            raise UserError('No past package found for the selected suspension period.')

        # Verify the compatibility: if the current package is unlimited, the past package must also be unlimited
        if self.active_package_id.product_id.is_unlimited and not past_package_ids[0].product_id.is_unlimited:
            raise UserError('The active package is unlimited, so the past package must also be unlimited for suspension.')

        return self.suspend_active_package()

