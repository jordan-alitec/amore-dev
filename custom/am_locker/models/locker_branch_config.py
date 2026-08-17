from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class LockerBranchConfig(models.Model):
    _name = 'locker.branch.config'
    _description = 'Locker Branch Configuration'

    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    rows = fields.Integer(string='Rows', default=1)
    columns = fields.Integer(string='Columns', default=1)
    locker_ids = fields.One2many('branch.locker', 'branch_locker_config_id', string='Lockers')
    grid_html = fields.Html(string='Locker Grid', compute='_compute_grid_html')
    is_locked = fields.Boolean(string='Locked', default=False, help='When locked, locker configuration cannot be modified')
    allow_change_config = fields.Boolean(string='Allow Change Config', compute='_compute_allow_change_config')

    def _compute_allow_change_config(self):
        is_admin = self.env.user.has_group('base.group_system')
        for record in self:
            record.allow_change_config = is_admin

    # @api.depends('locker_ids', 'rows', 'columns')
    def _compute_grid_html(self):
        for record in self:
            # This field is overridden by the locker_grid widget, so just provide a placeholder
            record.grid_html = '<div>Grid view handled by OWL widget</div>'


    def create_lockers(self):
        self.ensure_one()
        if self.is_locked:
            raise UserError('Cannot create lockers. This locker configuration is locked.')

        # Clear existing lockers
        self.locker_ids.unlink()

        lockers = []
        for row in range(1, self.rows + 1):
            for column in range(1, self.columns + 1):
                locker = (0, 0, {
                    'name': f'R{row}C{column}',
                    'row': row,
                    'column': column,
                    'is_available': True,
                    'branch_locker_config_id': self.id,
                })
                lockers.append(locker)

        self.locker_ids = lockers
        return True

    def action_open_locker(self, locker_id):
        """Open locker record in popup form view"""
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'branch.locker',
            'res_id': locker_id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': self.env.context,
        }


