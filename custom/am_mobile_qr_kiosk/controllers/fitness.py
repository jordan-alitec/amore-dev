# -*- coding: utf-8 -*-
import json
import logging

from odoo import http
from odoo.exceptions import ValidationError
from odoo.http import request
from odoo.addons.am_mobile_api.controllers.fitness import AmoreFitnessApiController

_logger = logging.getLogger(__name__)


class AmoreFitnessApiQrController(AmoreFitnessApiController):
    @http.route(
        ["/amore/api/qr/generate", "/amore/api/kiosk/qr-token/issue"],
        type="json",
        auth="none",
        methods=["POST"],
        csrf=False,
    )
    def issue_kiosk_qr_token(self, **post):
        """
        Bridge controller that keeps QR issue API in dedicated module.
        """
        err = self._check_api_key()
        if err:
            return err

        try:
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")

            # Allow compact payload keys from mobile client.
            membership_id = params.get("membership_id") or params.get("m")
            if not membership_id:
                return self._error_response("membership_id is required")

            partner = self._get_partner_by_membership(membership_id)

            payload = {
                "m": partner.membership or membership_id,
                "lo": params.get("longitude", params.get("lo")),
                "la": params.get("latitude", params.get("la")),
                "bc": params.get("branch_code", params.get("bc")),
                "exp": params.get("exp"),
            }

            token_result = request.env["res.partner"].sudo().kiosk_create_qr_token(payload)
            if not token_result.get("success"):
                return self._error_response(token_result.get("error") or "Failed to issue QR token", 500)

            return {
                "success": True,
                "token": token_result.get("token"),
            }
        except ValidationError as e:
            return self._error_response(str(e), 404)
        except Exception as e:
            _logger.error("Failed to issue kiosk QR token from bridge: %s", str(e))
            return self._error_response("Failed to issue kiosk QR token", 500)
