from odoo import fields, models


class GymEntryLog(models.Model):
    _inherit = "gym.entry.log"

    branch_id = fields.Many2one("res.company", string="Branch", default=lambda self: self.env.company)
