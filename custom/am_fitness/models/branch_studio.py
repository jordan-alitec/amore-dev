from odoo import models, fields, api
from odoo.api import SUPERUSER_ID
from odoo.exceptions import AccessError


class BranchStudio(models.Model):
    _name = 'branch.studio'
    _description = 'Branch Studio'

    @api.model
    def _can_edit_studio_spot_max(self):
        """Class limit (`spot_max`) may only be changed by Amore administrators."""
        user = self.env.user
        if not user:
            return False
        if user.id == SUPERUSER_ID or getattr(self.env, 'su', False):
            return True
        return user.has_group('am_master.group_admin')

    name = fields.Char('Name', required=True)
    company_id = fields.Many2one(
        'res.company', 'Branch',
        default=lambda self: self.env.company,
    )
    spot_max = fields.Integer('Class Limit')

    blocked_spot_ids = fields.Many2many(
        'branch.studio.spot.number',
        'branch_studio_blocked_number_rel',
        'studio_id',
        'spot_number_id',
        string='Blocked Spots',
    )

    # ---------- dynamic numbers up to spot_max ----------
    @api.model
    def _ensure_spot_numbers_upto(self, max_n):
        """Create branch.studio.spot.number records from 1..max_n if missing."""
        if max_n <= 0:
            return

        SpotNum = self.env['branch.studio.spot.number']
        existing = SpotNum.search([('number', '<=', max_n)]).mapped('number')
        existing_set = set(existing)

        to_create = []
        for n in range(1, max_n + 1):
            if n not in existing_set:
                to_create.append({
                    'name': str(n),
                    'number': n,
                })

        if to_create:
            SpotNum.create(to_create)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'spot_max' in vals and not self._can_edit_studio_spot_max():
                raise AccessError(
                    'Only Amore administrators may set the studio class limit (spot maximum).'
                )
        records = super().create(vals_list)
        max_spot = max((vals.get('spot_max') or 0) for vals in vals_list) if vals_list else 0
        if max_spot:
            self._ensure_spot_numbers_upto(max_spot)
        return records

    def write(self, vals):
        if 'spot_max' in vals and not self._can_edit_studio_spot_max():
            raise AccessError(
                'Only Amore administrators may change the studio class limit (spot maximum).'
            )
        res = super().write(vals)
        if 'spot_max' in vals:
            for studio in self:
                studio.blocked_spot_ids = [(5, 0, 0)]
            # after write, check the largest spot_max among updated records
            max_spot = max(self.mapped('spot_max') or [0])
            if max_spot:
                self._ensure_spot_numbers_upto(max_spot)
        return res

    @api.depends('name', 'company_id')
    def _compute_display_name(self):
        for record in self:
            record.display_name = f'{record.name} ({record.company_id.company_registry})'

class BranchStudioSpotNumber(models.Model):
    _name = 'branch.studio.spot.number'
    _description = 'Studio Spot Number'

    name = fields.Char(required=True)
    number = fields.Integer(required=True, index=True)
    