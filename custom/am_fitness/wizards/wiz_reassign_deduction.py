from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class WizReassignDeduction(models.TransientModel):
    _name = 'wiz.reassign.deduction'
    _description = 'Reassign Fitness Package Deductions'

    source_package_id = fields.Many2one(
        'service.package', 'Source Package', required=True, readonly=True,
    )
    partner_id = fields.Many2one(
        'res.partner', 'Member', related='source_package_id.partner_id', readonly=True, store=False,
    )
    destination_package_id = fields.Many2one(
        'service.package', 'Destination Package', required=True,
        domain="[('partner_id', '=', partner_id), ('division', '=', 'fitness'),"
               " ('id', '!=', source_package_id), ('state', '!=', 'cancelled')]",
    )
    from_date = fields.Date('From Date', required=True)
    to_date = fields.Date('To Date', required=True, default=fields.Date.context_today)

    preview_usage_ids = fields.Many2many(
        'package.usage', compute='_compute_preview_usage_ids',
        string='Deductions in Range',
    )
    preview_count = fields.Integer(compute='_compute_preview_usage_ids')
    preview_qty_total = fields.Integer('Total Qty', compute='_compute_preview_usage_ids')
    preview_penalty_total = fields.Integer('Total Penalty Days', compute='_compute_preview_usage_ids')

    @api.depends('source_package_id', 'from_date', 'to_date')
    def _compute_preview_usage_ids(self):
        for wiz in self:
            usages = wiz._search_usages()
            wiz.preview_usage_ids = usages
            wiz.preview_count = len(usages)
            wiz.preview_qty_total = sum(int(abs(u.amount)) for u in usages)
            wiz.preview_penalty_total = sum(usages.mapped('penalty_day'))

    def _search_usages(self):
        self.ensure_one()
        if not (self.source_package_id and self.from_date and self.to_date):
            return self.env['package.usage']
        if self.from_date > self.to_date:
            return self.env['package.usage']
        return self.env['package.usage'].search([
            ('service_package_id', '=', self.source_package_id.id),
            ('state', '=', 'used'),
            ('deduction_date', '>=', self.from_date),
            ('deduction_date', '<=', self.to_date),
        ])

    def action_confirm(self):
        self.ensure_one()
        if not self.env.user.has_group('am_view_access.cap_package_extension_manage'):
            raise AccessError('You do not have access to reassign package deductions.')

        source = self.source_package_id
        destination = self.destination_package_id

        if not source or not destination:
            raise UserError('Source and destination packages are required.')
        if source.id == destination.id:
            raise UserError('Source and destination must be different packages.')
        if source.partner_id.id != destination.partner_id.id:
            raise UserError('Source and destination must belong to the same member.')
        if source.division != 'fitness' or destination.division != 'fitness':
            raise UserError('Both packages must be in the Fitness division.')
        if destination.state == 'cancelled':
            raise UserError('Destination package is cancelled.')
        if self.from_date > self.to_date:
            raise UserError('"From Date" must be on or before "To Date".')

        usages = self._search_usages()
        if not usages:
            raise UserError('No deductions found in the selected range.')

        moved = source.transfer_usages_to(destination, self.from_date, self.to_date)

        summary = (
            'Reassigned %s of %s deduction(s) from %s to %s for the period %s to %s.'
        ) % (
            len(moved), len(usages),
            source.display_name, destination.display_name,
            self.from_date, self.to_date,
        )
        source.message_post(body=summary)
        destination.message_post(body=summary)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Deductions Reassigned',
                'message': summary,
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            },
        }
