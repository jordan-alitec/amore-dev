from odoo import models


class IrWebsocket(models.AbstractModel):
    _inherit = "ir.websocket"

    _KIOSK_MONITOR_CHANNEL_PREFIX = "kiosk.monitor.branch."

    def _can_subscribe_kiosk_monitor_branch(self, branch_id):
        """Deny kiosk monitor channels unless a dependent UI authorizes them."""
        return False

    def _filter_kiosk_monitor_channels(self, channels):
        filtered = []
        for channel in channels:
            if not isinstance(channel, str):
                filtered.append(channel)
                continue
            if not channel.startswith(self._KIOSK_MONITOR_CHANNEL_PREFIX):
                filtered.append(channel)
                continue
            branch_value = channel[len(self._KIOSK_MONITOR_CHANNEL_PREFIX) :]
            try:
                branch_id = int(branch_value)
            except (TypeError, ValueError):
                continue
            if self._can_subscribe_kiosk_monitor_branch(branch_id):
                filtered.append(channel)
        return filtered

    def _build_bus_channel_list(self, channels):
        return super()._build_bus_channel_list(
            self._filter_kiosk_monitor_channels(list(channels))
        )
