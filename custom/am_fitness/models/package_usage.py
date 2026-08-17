from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class PackageUsage(models.Model):
    _inherit = 'package.usage'

    penalty_day = fields.Integer('Penalty Days', help='Days lost because of no show for unlimited packages', default=0)
    is_fitness = fields.Boolean('Is Fitness')
    fitness_usage_source = fields.Char(
        string='Fitness Usage Source',
        compute='_compute_fitness_usage_source',
        help='Shows whether this usage is linked to a class booking, gym check-in, or PT booking.',
    )

    def _compute_fitness_usage_source(self):
        usage_ids = self.ids
        class_counts = {}
        gym_counts = {}

        if usage_ids:
            class_groups = self.env['class.booking'].sudo().read_group(
                [('package_usage_id', 'in', usage_ids)],
                ['package_usage_id'],
                ['package_usage_id'],
            )
            class_counts = {
                group['package_usage_id'][0]: group['package_usage_id_count']
                for group in class_groups
                if group.get('package_usage_id')
            }

            gym_groups = self.env['gym.usage'].sudo().read_group(
                [('package_usage_id', 'in', usage_ids)],
                ['package_usage_id'],
                ['package_usage_id'],
            )
            gym_counts = {
                group['package_usage_id'][0]: group['package_usage_id_count']
                for group in gym_groups
                if group.get('package_usage_id')
            }

        has_pt_booking = 'pt_booking_id' in self._fields
        for rec in self:
            sources = []
            if class_counts.get(rec.id):
                sources.append('Fitness Class')
            if gym_counts.get(rec.id):
                sources.append('Gym Check-In')
            if has_pt_booking and rec.pt_booking_id:
                sources.append('Personal Training')
            rec.fitness_usage_source = ', '.join(sources) if sources else 'Manual / Other'

    # def compute_package_usage_penalty(self):
    #     """
    #     from a recordset of package usage, compute the penalty days, and apply the penalty to the service package
    #     """
    #     service_package_to_update_ids = self.env['service.package']
    #     to_update_service_package = False
    #     for rec in self.filtered(lambda r: r.package_type == 'service'):
    #         # get the service package
    #         service_package_id = rec.service_package_id
    #         if not service_package_id:
    #             continue
    #
    #         # get the forfeited class booking
    #         forfeited_class_booking_count = self.env['class.booking'].search_count([('package_usage_id', '=', rec.id),
    #                                                                                 ('state', 'in', ['forfeited'])])
    #         if service_package_id.qty_unit in ['unit', 'entry']:
    #             rec.qty = forfeited_class_booking_count >= 2 and 1 or 0
    #         else:
    #             rec.penalty_day = forfeited_class_booking_count > 0 and 1 or 0
    #             to_update_service_package = True
    #             service_package_to_update_ids |= service_package_id
    #
    #         rec.button_confirm()
    #
    #     if to_update_service_package:
    #         service_package_to_update_ids.update_penalty_days()

