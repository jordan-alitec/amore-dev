import hashlib
import json
import logging
import time

from odoo import api, models
_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = "res.partner"

    @api.model
    def kiosk_create_qr_token(self, payload):
        """
        Override to safely parse configurable TTL from settings params.
        Keeps behavior from am_fitness_kiosk and only hardens parsing.
        """
        client = self._get_kiosk_redis_client()
        if client is None:
            return {
                "success": False,
                "error": "Redis is not configured for kiosk QR tokens",
            }

        ttl_raw = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("am_kiosk_qr.ttl_seconds", "120")
        )
        try:
            ttl_param = int(ttl_raw or 120)
        except (TypeError, ValueError):
            ttl_param = 120
        default_ttl = max(10, min(ttl_param, 600))

        # If mobile provides exp (unix timestamp), derive ttl from exp - now.
        ttl = default_ttl
        exp_raw = (payload or {}).get("exp")
        if exp_raw is not None:
            try:
                exp_ts = int(float(exp_raw))
                ttl = exp_ts - int(time.time())
                if ttl <= 0:
                    return {
                        "success": False,
                        "error": "QR token is already expired",
                    }
                ttl = min(ttl, 330)
            except (TypeError, ValueError):
                return {
                    "success": False,
                    "error": "Invalid exp format",
                }

        payload = payload or {}
        member_id = payload.get("m") or payload.get("member_id")
        member_hash = (
            hashlib.sha1(member_id.encode("utf-8")).hexdigest()[:16]
            if isinstance(member_id, str) and member_id
            else None
        )
        member_index_key = (
            "am_kiosk_qr:idx:" + member_hash if member_hash else None
        )

        # Reuse unexpired token for same member to reduce repeated QR generation.
        if member_index_key:
            try:
                existing_token_id = client.get(member_index_key)
                if isinstance(existing_token_id, bytes):
                    existing_token_id = existing_token_id.decode("utf-8")
                if existing_token_id:
                    existing_token_key = "am_kiosk_qr:" + existing_token_id
                    existing_payload = client.get(existing_token_key)
                    if existing_payload:
                        existing_ttl = client.ttl(existing_token_key) or default_ttl
                        return {
                            "success": True,
                            "token": "kq." + existing_token_id,
                            "expires_in": max(1, int(existing_ttl)),
                        }
                    client.delete(member_index_key)
            except Exception:
                _logger.warning(
                    "Failed to check existing kiosk QR token for member=%s",
                    member_id,
                )

        token_id = self._generate_kiosk_qr_token_id()
        key = "am_kiosk_qr:" + token_id
        try:
            result = client.setex(key, ttl, json.dumps(payload))
            if member_index_key:
                client.setex(member_index_key, ttl, token_id)
            _logger.info("Stored kiosk QR token key=%s ttl=%s result=%s", key, ttl, result)
        except Exception:
            return {
                "success": False,
                "error": "Failed to store QR token",
            }

        return {
            "success": True,
            "token": "kq." + token_id,
            "expires_in": ttl,
        }
