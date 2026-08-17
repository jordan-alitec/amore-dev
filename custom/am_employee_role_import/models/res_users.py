# -*- coding: utf-8 -*-

from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    employee_role_import_role = fields.Char(
        string="Imported Employee Role",
        copy=False,
        index=True,
        readonly=True,
        help="Last normalized Role value imported by the Amore employee role importer.",
    )
