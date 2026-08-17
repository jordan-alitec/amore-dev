from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class YearBenefitCategory(models.Model):
    _name = "year.benefit.category"
    _description = "Anniversary Discount Category"

    name = fields.Char(string="Name", required=True)
    active = fields.Boolean(string="Active", default=True)