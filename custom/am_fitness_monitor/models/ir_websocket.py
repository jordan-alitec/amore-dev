from odoo import models
from odoo.exceptions import AccessError, UserError


class IrWebsocket(models.AbstractModel):
    _inherit = "ir.websocket"

    def _can_subscribe_kiosk_monitor_branch(self, branch_id):
        try:
            self.env["member.checkin"]._get_authorized_monitor_branch(branch_id)
        except (AccessError, UserError):
            return False
        return True
