from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class IrActionServer(models.Model):
    _inherit = 'ir.actions.server'

    comment = fields.Text('Comment and Description', help='This field is used to add a comment or description for the action server. It can be used to provide additional context or instructions for users who will execute this action.')
    visible_in_master_menu = fields.Boolean('Visible in Master Menu', default=False, help='If checked, this action will be visible in the Master Menu. This is useful for actions that need to be easily accessible from the main menu of the application.')