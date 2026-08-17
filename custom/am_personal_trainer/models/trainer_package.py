from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ServicePackageReservation(models.Model):
    _inherit = 'service.package.reservation'

    package_id = fields.Many2one('service.package', 'Service package', ondelete='cascade')
    booking_id = fields.Many2one('trainer.booking', 'Booking', ondelete='cascade')
    partner_id = fields.Many2one('res.partner', 'Partner', related="package_id.partner_id")

    name = fields.Char('Note', states={'reserved': [('readonly', True)]}, readonly=False)
    qty = fields.Integer('Qty', default=1, readonly=False, states={'reserved': [('readonly', True)]})
    state = fields.Selection(selection_add=[
        ('book', 'Booked'),
        ('absent', 'Absent'),
        ('checked_in', 'Checked In'),
        ('cancelled', 'Cancelled')
    ], ondelete={
        'open': 'cascade',
        'book': 'cascade',
        'absent': 'cascade',
        'checked_in': 'cascade',
        'cancelled': 'cascade',
    }, readonly=True)

    # Customer book
    def button_trainer_book(self):
        self.ensure_one()
        if self.state == 'book':
            return

        # When the underlying PT product/product template is configured to
        # require a fitness package, enforce that the member also has a valid
        # fitness package at booking time.
        package = self.package_id
        partner = package.partner_id
        if package and partner and package.product_id:
            product_tmpl = package.product_id.product_tmpl_id
            requires_fitness = getattr(product_tmpl, "required_fitness_package", False)

            if requires_fitness and not partner.has_valid_gym_package(
                booking_date=self.booking_id.datetime_start.date(), peak_periods=False
            ):
                raise UserError(
                    _(
                        "Member %s requires a valid fitness package to book this PT session, but none was found."
                    )
                    % (partner.name,)
                )

        self.state = 'book'
        self.booking_id.write({
            'partner_id': self.package_id.partner_id.id,
            'state': 'book',
        })
        if self.package_id.qty < 0:
            raise UserError('Insufficient quantity in the package')

    # Customer Unbook
    def button_trainer_cancel_booking(self):
        self.ensure_one()
        if self.state == 'cancelled':
            return
        self.booking_id.write({
            'partner_id': self.package_id.partner_id.id,
            'state': 'book',
        })
        self.state = 'cancelled'

    # Button Customer Check In
    def button_member_checkin(self):
        self.ensure_one()
        if self.state != 'book':
            raise UserError(f'You are no longer allow to check in to this trainer slot')

        self.booking_id.write({
            'state': 'checked_in',
        })
        self.package_id.qty += - self.qty
        self.state = 'checked_in'

        return {
            'success': True,
            'member': {
                'name': self.package_id.partner_id.name,
                'partner_id': self.package_id.partner_id.id
            },
        }

    def _action_member_absent(self):
        self.ensure_one()

        self.booking_id.write({
            'state': 'absent',
        })
        self.package_id.qty += - self.qty
        self.state = 'absent'

        return {
            'success': True,
            'member': {
                'name': self.package_id.partner_id.name,
                'partner_id': self.package_id.partner_id.id
            },
        }

#         Coordinate is important?

class ServicePackage(models.Model):
    _inherit = 'service.package'

    def button_pt_reserve(self, booking_id=False):
        """
        Add a pt reservation to the package
        """
        self.ensure_one()

        if not booking_id:
            raise ValidationError("Booking is not defined")

        booking_id.partner_id = self.partner_id.id
        vals = {'name': 'Personal Trainer Reservation','booking_ref': booking_id.display_name, 'booking_id': booking_id.id, 'state': 'book',
                'qty': 1}
        booking_id.state='book'
        self.reservation_ids = [(0, 0, vals)]

    def _get_product_activity_id(self):
        self.ensure_one()
        return self.product_id.service_ids[0].id

