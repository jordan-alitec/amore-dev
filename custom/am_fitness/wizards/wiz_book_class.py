from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizBookClass(models.TransientModel):
    _name = 'wiz.book.class'
    _description = 'Book Class'

    class_schedule_id = fields.Many2one('class.schedule', 'Class Schedule', required=True)
    is_waiting_list = fields.Boolean('Waiting List')
    partner_id = fields.Many2one('res.partner', 'Member')
    select_spot = fields.Boolean('Select Spot')

    def action_book_class(self):
        return self.class_schedule_id.book_class(self.partner_id, self.is_waiting_list, select_spot=self.select_spot)