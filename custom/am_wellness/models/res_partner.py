from odoo import api, models, fields
import logging

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _get_current_wellness_service_package(self, booking_date=None):
        """Return the current valid wellness service package for the member."""
        self.ensure_one()
        booking_date = booking_date or fields.Date.today()
        domain = [
            ('partner_id', '=', self.id),
            ('qty', '>', 0),
            ('state', 'in', ['new', 'valid']),
            ('division', '=', 'wellness'),
            '|',
            ('expiry_date', '>', booking_date),
            ('expiry_date', '=', False),
        ]
        return self.env['service.package'].sudo().search(domain)

    def _wellness_package_allows_booking_category(self, category_id, booking_date=None):
        """Return True when the current wellness package supports the booking category."""
        self.ensure_one()
        if not category_id:
            return False
        package = self._get_current_wellness_service_package(booking_date=booking_date)
      
        if not package:
            return False

        package_activities = package.product_id.product_activity_id | package.product_id.service_ids

        allowed_category_ids = package_activities.mapped('service_type_id')
        return category_id in allowed_category_ids

    def action_open_unsigned_therapy_order(self):
        self.ensure_one()
        domain = [('partner_id', '=', self.id),('signed_form','=',False)]
        record_ids = self.env['therapy.order'].search(domain)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Unsigned Therapy Orders',
            'view_mode': 'tree,form',
            'res_model': 'therapy.order',
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        return action
