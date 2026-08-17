# -*- coding: utf-8 -*-

from odoo import fields, models


class PackageExtensionRejectReason(models.Model):
    _name = "package.extension.reject.reason"
    _description = "Package Extension Rejection Reason"
    _order = "name"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    is_other = fields.Boolean(
        string='Is "Others"',
        default=False,
        help="If enabled, users must provide a custom rejection reason when selecting this option.",
    )

