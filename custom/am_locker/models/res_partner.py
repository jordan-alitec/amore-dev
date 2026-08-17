from odoo import api, fields, models
from datetime import date, timedelta


class ResPartner(models.Model):
    _inherit = 'res.partner'

    locker_count = fields.Integer('Locker Count', compute='_compute_locker_count')
    locker_summary = fields.Text('Locker', compute='_compute_locker_summary')
    locker_status_color = fields.Char('Locker Button Color', compute='_compute_locker_color')

    def _get_locker_summary(self):
        self.ensure_one()
        lockers = self.env['branch.locker'].sudo().search([('partner_id', '=', self.id)])
        lines = []
        for locker in lockers:
            name = locker.name or ''
            branch_code = locker.branch_locker_config_id.company_id.company_registry or ''
            expiry = locker.expiry_date.strftime('%d/%m/%y') if locker.expiry_date else ''
            lines.append(f"{name} ({branch_code}) - Expiry Date: {expiry}")
        return '\n'.join(lines)

    @api.depends('locker_count')
    def _compute_locker_summary(self):
        for rec in self:
            rec.locker_summary = rec._get_locker_summary()

    def _compute_locker_count(self):
        for rec in self:
            domain = [('partner_id', '=', rec.id)]
            rec.locker_count = self.env['branch.locker'].sudo().search_count(domain)

    def _compute_locker_color(self):
        for rec in self:
            button_class = 'btn-primary'
            lockers = self.env['branch.locker'].sudo().search([('partner_id', '=', rec.id)])
            if lockers:
                for locker in lockers:
                    if locker.expiry_date and date.today() > locker.expiry_date - timedelta(days=30):
                        button_class = 'btn-danger'
                        break
            rec.locker_status_color = button_class

    def action_show_locker(self):
        self.ensure_one()
        domain = [('partner_id', '=', self.id)]
        record_ids = self.env['branch.locker'].search(domain)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Locker',
            'view_mode': 'tree,form',
            'res_model': 'branch.locker',
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        return action