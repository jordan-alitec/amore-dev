from odoo import api, models

class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model
    def get_current_company_info(self):
        """Get info about the current active company"""
        company = self.env.company
        return {
            'id': company.id,
            'name': company.name,
        }