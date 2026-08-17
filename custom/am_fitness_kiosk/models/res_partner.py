# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError, UserError
from datetime import datetime, timedelta
import math
import pytz
import logging
import json
import base64
import os

from psycopg2 import OperationalError

try:
    import redis
except Exception:  # pragma: no cover - optional dependency
    redis = None

_logger = logging.getLogger(__name__)

# Time block configuration constants
TIME_BLOCK_BUFFER_MINUTES = 15
TIME_BLOCK_RANGE_HOURS = 4
MAX_KIOSK_QR_PAYLOAD_LENGTH = 1024
# Redis-backed token settings
KIOSK_QR_TOKEN_PREFIX = "kq."
KIOSK_QR_REDIS_KEY_PREFIX = "am_kiosk_qr:"
KIOSK_QR_DEFAULT_TTL_SECONDS = 120
KIOSK_QR_MAX_DISTANCE_M = 1000.0


class ResPartner(models.Model):
    _inherit = "res.partner"

    @api.model
    def _get_kiosk_context_company(self):
        company_id = self.env.context.get("am_fitness_kiosk_company_id")
        registry = self.env.context.get("am_fitness_kiosk_company_registry")
        if not company_id or not registry:
            raise AccessError(_("Invalid kiosk session"))

        company = self.env["res.company"].sudo().browse(int(company_id)).exists()
        if not company or company.company_registry != registry:
            raise AccessError(_("Invalid kiosk branch"))
        return company

    @api.model
    def _get_kiosk_partner_domain(self, company):
        registry = company.company_registry
        return [
            ("is_company", "=", False),
            "|",
            ("branch_code", "=", registry),
            ("home_branch_code", "=", registry),
        ]

    @api.model
    def _check_kiosk_scan_caller(self, company):
        """Authorize the model adapter independently of forgeable context."""
        is_public_adapter = bool(
            self.env.context.get("_am_fitness_kiosk_public_request")
        )
        if is_public_adapter:
            if not self.env.su:
                raise AccessError(_("Invalid kiosk session"))
            return True
        if not self.env.user._is_internal():
            raise AccessError(_("Invalid kiosk session"))
        if not self.env.su and (
            company != self.env.company or company not in self.env.user.company_ids
        ):
            raise AccessError(_("Invalid kiosk session"))
        return True

    def _ensure_kiosk_partner_company(self, company):
        self.ensure_one()
        registry = company.company_registry
        if self.branch_code != registry and self.home_branch_code != registry:
            raise AccessError(_("Member does not belong to this kiosk branch"))

    def get_single_gym_package(self, booking_date=None, peak_periods=False, company_id=False):
        if not company_id and self.env.context.get("am_fitness_kiosk_company_id"):
            company_id = self.env.context["am_fitness_kiosk_company_id"]
        if company_id and not peak_periods:
            self.ensure_one()
            branch = self.env["res.company"].browse(company_id).exists()
            package = self.env["service.package"]._get_usable_gym_package(
                self,
                branch,
                booking_date or fields.Datetime.now(),
            )
            if not package:
                return {}
            return {
                "id": package.id,
                "name": package.name or "",
                "product_id": {
                    "id": package.product_id.id,
                    "name": package.product_id.name or "Gym Package",
                },
            }
        return super().get_single_gym_package(
            booking_date=booking_date,
            peak_periods=peak_periods,
            company_id=company_id,
        )

    def has_valid_gym_package(
        self,
        booking_date=None,
        peak_periods=False,
        company_id=False,
        include_waiting_list=False,
    ):
        if not company_id and self.env.context.get("am_fitness_kiosk_company_id"):
            company_id = self.env.context["am_fitness_kiosk_company_id"]
        return super().has_valid_gym_package(
            booking_date=booking_date,
            peak_periods=peak_periods,
            company_id=company_id,
            include_waiting_list=include_waiting_list,
        )

    # -------------------------------------------------------------------------
    # Redis-backed QR token helpers (short opaque IDs)
    # -------------------------------------------------------------------------

    @api.model
    def _get_kiosk_redis_client(self):
        """
        Build a Redis client for kiosk QR tokens.

        Supported config params:
        - am_kiosk_qr.redis_host
        - am_kiosk_qr.redis_port
        - am_kiosk_qr.redis_db
        - am_kiosk_qr.redis_password
        - am_kiosk_qr.redis_ssl
        """
        if redis is None:
            return None

        icp = self.env["ir.config_parameter"].sudo()

        try:
            host = icp.get_param("am_kiosk_qr.redis_host", "localhost")
            port = int(icp.get_param("am_kiosk_qr.redis_port", "6379") or "6379")
            db = int(icp.get_param("am_kiosk_qr.redis_db", "0") or "0")
            password = icp.get_param("am_kiosk_qr.redis_password") or None
            ssl_raw = icp.get_param("am_kiosk_qr.redis_ssl", "True")
            use_ssl = str(ssl_raw).lower() in ("1", "true", "yes", "on")

            client = redis.Redis(
                host=host,
                port=port,
                db=db,
                password=password,
                ssl=use_ssl,
                socket_connect_timeout=3,
                socket_timeout=3,
                health_check_interval=30,
            )

            client.ping()
 
            return client

        except Exception as error:
            _logger.warning(
                "Kiosk QR Redis connection failed (%s)",
                type(error).__name__,
            )
            return None
    @api.model
    def _generate_kiosk_qr_token_id(self):
        """
        Generate a short opaque token ID (no payload, only identifier).
        """
        raw = os.urandom(10)  # 80 bits of entropy
        token_id = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        return token_id


    @api.model
    def _get_kiosk_qr_token_payload(self, token):
        """
        Read a kiosk QR token payload from Redis without consuming it:
          - On success: returns (True, payload_dict or None, None)
          - On failure/expired: returns (False, None, error_message)
        """
        if not isinstance(token, str) or not token.startswith(KIOSK_QR_TOKEN_PREFIX):
            return False, None, "Invalid kiosk QR token format"

        client = self._get_kiosk_redis_client()
        if client is None:
            return False, None, "Redis is not configured for kiosk QR tokens"

        token_id = token[len(KIOSK_QR_TOKEN_PREFIX) :]
        key = KIOSK_QR_REDIS_KEY_PREFIX + token_id

        try:
            value = client.get(key)
        except Exception as error:
            _logger.error(
                "Kiosk QR token lookup failed (%s)", type(error).__name__
            )
            return False, None, "Failed to resolve QR token"

        if not value:
            return False, None, "QR token is invalid or has expired"

        try:
            payload = json.loads(value.decode("utf-8") if isinstance(value, bytes) else value)
        except Exception as error:
            _logger.warning(
                "Kiosk QR payload decoding failed (%s)",
                type(error).__name__,
            )
            return False, None, "QR token payload is corrupted"

        return True, payload, None

    @api.model
    def kiosk_decrypt_qr_payload(self, payload):
    
        """
        Resolve an opaque Redis-backed kiosk QR token produced by the mobile app.

        Only `kq.` tokens are accepted. Legacy Fernet/v2/v3 QR payloads are no
        longer supported because the kiosk flow must validate Redis-backed
        opaque tokens on the backend instead of decrypting reusable payloads
        locally.

        :param str payload: Raw string scanned from the QR code.
        :return dict: {
            'success': bool,
            'member_number': str or False,
            'decrypted_data': dict or False,
            'error': str or False,
        }
        """
        result = {
            "success": False,
            "member_number": False,
            "decrypted_data": False,
            "error": False,
        }

        try:
            kiosk_company = self._get_kiosk_context_company()
        except AccessError as error:
            result["error"] = str(error)
            return result

        if not payload or not isinstance(payload, str):
            result["error"] = "Empty or invalid payload"
            return result

        payload = payload.strip()
        if len(payload) > MAX_KIOSK_QR_PAYLOAD_LENGTH:
            result["error"] = _("QR payload is too large (max %s characters)") % MAX_KIOSK_QR_PAYLOAD_LENGTH
            return result

        if not payload.startswith(KIOSK_QR_TOKEN_PREFIX):
            result["error"] = "Payload does not look like encrypted token"
            return result

        ok, token_payload, token_error = self._get_kiosk_qr_token_payload(payload)
        if not ok:
            result["error"] = token_error or "Failed to resolve QR token"
            return result
        data = token_payload or {}

        if not isinstance(data, dict):
            result["error"] = "Decrypted data is not a JSON object"
            return result

        # Support compact payload keys used by Redis-backed kiosk tokens.
        if "m" in data and "member_id" not in data:
            data["member_id"] = data.get("m")
        if "lo" in data and "longitude" not in data:
            data["longitude"] = data.get("lo")
        if "la" in data and "latitude" not in data:
            data["latitude"] = data.get("la")
        if "bc" in data and "branch_code" not in data:
            data["branch_code"] = data.get("bc")

        branch_code = data.get("branch_code")
        if branch_code and str(branch_code).strip() != kiosk_company.company_registry:
            result["error"] = "QR code is not valid for this kiosk branch"
            return result

        member_id = data.get("member_id")
        if not member_id or not isinstance(member_id, str):
            result["error"] = "Decrypted data missing member_id"
            return result

        # ------------------------------------------------------------------
        # Additional validation:
        # 1) exp must still be in the future
        # 2) latitude/longitude must be within 1000 meters of kiosk location
        # ------------------------------------------------------------------

        sg_tz = pytz.timezone("Asia/Singapore")
        now_utc = fields.Datetime.now()
        now_local = (
            pytz.UTC.localize(now_utc) if now_utc.tzinfo is None else now_utc
        ).astimezone(sg_tz)

        # 1) Validate expiry using the Redis payload expiry timestamp.
        exp_ts = data.get("exp")
        if exp_ts is None:
            result["error"] = "Invalid exp format in decrypted data"
            return result
        try:
            exp_local = datetime.fromtimestamp(int(float(exp_ts)), sg_tz)
        except Exception:
            result["error"] = "Invalid exp format in decrypted data"
            return result
        if now_local > exp_local:
            result["error"] = "QR code has expired"
            return result

        # 2) Validate coordinates – must be within 1000 meters of kiosk/company
        lat_str = data.get("latitude")
        lon_str = data.get("longitude")
        try:
            latitude = float(lat_str)
            longitude = float(lon_str)
        except (TypeError, ValueError):
            result["error"] = "Invalid latitude/longitude in decrypted data"
            return result

        try:
            distance = kiosk_company.calculate_distance(latitude, longitude)
        except Exception as error:
            _logger.warning(
                "Kiosk QR distance validation failed (%s)",
                type(error).__name__,
            )
            distance = None

        # Distance must be defined and within 1000 meters.
        if distance is None or distance > KIOSK_QR_MAX_DISTANCE_M:
            result["error"] = "QR code location too far from kiosk"
            return result

        # Normalise numeric fields back into the payload for later use
        data["latitude"] = latitude
        data["longitude"] = longitude
        data["distance_from_kiosk"] = distance

        # Optional: basic validation of membership format
        # if not self._validate_membership_format(member_id):
        #     result["error"] = "Invalid member_id format in decrypted data"
        #     return result

        result.update(
            {
                "success": True,
                "member_number": member_id,
                "decrypted_data": data,
                "error": False,
            }
        )
        return result

    @api.model
    def kiosk_find_similar_members(self, query, limit=5):
        """
        Find members similar to the provided barcode/member number.

        - Matches by membership field (case-insensitive, ilike)
        - Also tries name as a fallback if the query is short

        Returns lightweight data including avatar URL to show portraits.
        """
        if not query or not isinstance(query, str):
            return []

        try:
            kiosk_company = self._get_kiosk_context_company()
        except AccessError:
            return []

        query = query.strip()
        domain = self._get_kiosk_partner_domain(kiosk_company)

        # Prefer membership field match
        domain_membership = domain + [("membership", "ilike", query)]

        # For short queries, also allow partial name match as a fallback
        candidates = self.search_read(
            domain_membership, fields=["id", "name", "membership"], limit=limit
        )

        if not candidates:
            fallback_domain = domain + [
                "|",
                ("name", "ilike", query),
                ("ref", "ilike", query),
            ]
            candidates = self.search_read(
                fallback_domain, fields=["id", "name", "membership"], limit=limit
            )

        # Compose avatar URLs
        base = "/web/image?model=res.partner&field=avatar_128&id="
        results = []
        for rec in candidates:
            results.append(
                {
                    "id": rec["id"],
                    "name": rec.get("name"),
                    "membership": rec.get("membership"),
                    "avatar_url": f"{base}{rec['id']}",
                }
            )

        return results
    

    @api.model
    def _decode_member_identifier(self, member_number):
        """
        Helper to support both:
        - Plain membership numbers (e.g. 'NMC107795')
        - Redis-backed opaque kiosk tokens (`kq.`)

        If the input looks like a kiosk token, we reuse kiosk_decrypt_qr_payload
        so the same validation (time window + geo-distance) is applied.

        Returns (normalized_member_number, decrypted_data or None, error or None)
        """
        decrypted_data = None

        if isinstance(member_number, str):
            raw = member_number.strip()
            
            if raw.startswith(KIOSK_QR_TOKEN_PREFIX):
                decrypt_result = self.kiosk_decrypt_qr_payload(raw)
                if not decrypt_result.get("success"):
                    return member_number, None, decrypt_result.get("error") or "Failed to decrypt QR payload"
                decrypted_data = decrypt_result.get("decrypted_data") or {}
                member_number = decrypt_result.get("member_number") or member_number
            elif raw.startswith(("v2.", "v3.", "gAAAAA")):
                return member_number, None, "Payload does not look like encrypted token"

        return member_number, decrypted_data, None

    @api.model
    def action_check_in(
        self,
        member_number,
        latitude,
        longitude,
        request_id=None,
        _kiosk_serialization_retry=False,
        _kiosk_retry_marker=None,
    ):
        """
        Check-in method that implements the check-in flow.
        Supports both plain membership numbers and Redis-backed kiosk QR tokens.
        Returns JSON format with activities and check-in status.
        """
        try:
            kiosk_company = self._get_kiosk_context_company()
            self._check_kiosk_scan_caller(kiosk_company)
        except AccessError:
            return {
                "success": False,
                "error": _("Invalid kiosk session"),
            }

        is_public_request = bool(
            self.env.context.get("_am_fitness_kiosk_public_request")
        )
        if is_public_request:
            if (
                not isinstance(member_number, str)
                or not member_number.startswith(KIOSK_QR_TOKEN_PREFIX)
            ):
                return {"success": False, "error": "Invalid kiosk QR token format"}
            decrypt_result = self.kiosk_decrypt_qr_payload(member_number)
            if not decrypt_result.get("success"):
                return {
                    "success": False,
                    "error": decrypt_result.get("error")
                    or "Failed to decrypt QR payload",
                }
            decrypted_data = decrypt_result.get("decrypted_data") or {}
            member_number = decrypt_result.get("member_number")
            try:
                submitted_latitude = float(latitude)
                submitted_longitude = float(longitude)
                token_latitude = float(decrypted_data.get("latitude"))
                token_longitude = float(decrypted_data.get("longitude"))
            except (TypeError, ValueError):
                return {
                    "success": False,
                    "error": "Invalid latitude/longitude in decrypted data",
                }
            if not all(
                math.isfinite(value)
                for value in (
                    submitted_latitude,
                    submitted_longitude,
                    token_latitude,
                    token_longitude,
                )
            ) or not (
                math.isclose(
                    submitted_latitude,
                    token_latitude,
                    rel_tol=0.0,
                    abs_tol=1e-7,
                )
                and math.isclose(
                    submitted_longitude,
                    token_longitude,
                    rel_tol=0.0,
                    abs_tol=1e-7,
                )
            ):
                return {
                    "success": False,
                    "error": "QR code location does not match this request",
                }
        else:
            member_number, decrypted_data, decrypt_error = (
                self._decode_member_identifier(member_number)
            )
            if decrypt_error:
                return {
                    "success": False,
                    "error": decrypt_error,
                }
       
        # Search for member by membership number
        partner = self.env['res.partner'].sudo().search(
            self._get_kiosk_partner_domain(kiosk_company) + [('membership', '=', member_number)],
            limit=1,
        )
        _logger.debug("Kiosk action_check_in resolved an eligible member")
        if not partner:
            return {
                "success": False,
                "error": "Member not found",
            }

        # Check-in flow
        partner._ensure_kiosk_partner_company(kiosk_company)
        return partner.with_company(kiosk_company).with_context(
            allowed_company_ids=[kiosk_company.id],
            force_company=kiosk_company.id,
            am_fitness_kiosk_company_id=kiosk_company.id,
            am_fitness_kiosk_company_registry=kiosk_company.company_registry,
        )._action_check_in(
            request_id=request_id,
            _kiosk_serialization_retry=_kiosk_serialization_retry,
            _kiosk_retry_marker=_kiosk_retry_marker,
        )





    def _action_check_in(
        self,
        request_id=None,
        _kiosk_serialization_retry=False,
        _kiosk_retry_marker=None,
    ):
        """Compatibility wrapper for callers of the legacy partner interface."""
        self.ensure_one()
        kiosk_company = self._get_kiosk_context_company()
        self._ensure_kiosk_partner_company(kiosk_company)
        legacy_response = not self.env.context.get(
            "_am_fitness_kiosk_public_response"
        )
        return self.env["member.checkin"].with_context(
            _am_fitness_kiosk_legacy_response=legacy_response,
            _am_fitness_kiosk_serialization_retry=bool(
                _kiosk_serialization_retry
            ),
            _am_fitness_kiosk_retry_marker=_kiosk_retry_marker,
        ).submit_kiosk_scan(
            self,
            kiosk_company,
            request_id=request_id,
        )

    def _find_eligible_class_bookings(self, window_start, window_end, now_local):
        """Find eligible class bookings within time window"""
        # Find bookings in time window
        # For new check-ins: state='booked' and not started more than 15 minutes ago
        # For display: also include already checked-in ones (show_up, attended, forfeited) in time window
        cutoff_time = now_local - timedelta(minutes=TIME_BLOCK_BUFFER_MINUTES)
        cutoff_time_utc = cutoff_time.astimezone(pytz.UTC).replace(tzinfo=None)

        # Find new bookings that can be checked in
        new_bookings = self.env["class.booking"].sudo().search(
            [
                ("partner_id", "=", self.id),
                ("company_id", "=", self.env.company.id),
                ("state", "=", "booked"),
                ("class_start_datetime", ">=", window_start),
                ("class_start_datetime", "<=", window_end),
                (
                    "class_start_datetime",
                    ">=",
                    cutoff_time_utc,
                ),  # Not started more than 15 min ago
            ]
        )
        # Also find already checked-in bookings for display (but don't require cutoff)
        existing_bookings = self.env["class.booking"].search(
            [
                ("partner_id", "=", self.id),
                ("company_id", "=", self.env.company.id),
                ("state", "in", ["show_up", "attended", "forfeited"]),
                ("class_start_datetime", ">=", window_start),
                ("class_start_datetime", "<=", window_end),
            ]
        )

        return new_bookings | existing_bookings

    def _find_eligible_trainer_bookings(self, window_start, window_end, now_local):
        """Find eligible trainer bookings within time window"""
        cutoff_time = now_local - timedelta(minutes=TIME_BLOCK_BUFFER_MINUTES)
        cutoff_time_utc = cutoff_time.astimezone(pytz.UTC).replace(tzinfo=None)

        # Find new bookings that can be checked in
        new_bookings = self.env["trainer.booking"].search(
            [
                ("partner_id", "=", self.id),
                ("company_id", "=", self.env.company.id),
                ("state", "=", "book"),
                ("datetime_start", ">=", window_start),
                ("datetime_start", "<=", window_end),
                (
                    "datetime_start",
                    ">=",
                    cutoff_time_utc,
                ),  # Not started more than 15 min ago
            ]
        )

        # Also find already checked-in bookings for display
        existing_bookings = self.env["trainer.booking"].search(
            [
                ("partner_id", "=", self.id),
                ("company_id", "=", self.env.company.id),
                ("state", "in", ["checked_in", "complete"]),
                ("datetime_start", ">=", window_start),
                ("datetime_start", "<=", window_end),
            ]
        )

        return (new_bookings | existing_bookings).sorted(
            key=lambda b: b.datetime_start
        )

    def _process_class_booking_checkin(self, booking, member_checkin, checkin_time):
        """
        Process check-in for a class booking.
        Returns: (was_processed: bool, package_usage or False)
        """
        # Check if already checked-in (states: show_up, attended, forfeited)
        already_checked_in = booking.state in ["show_up", "attended", "forfeited"]

        if already_checked_in:
            # Already checked in - just return for display, don't consume
            return (False, False)

        # Validate package
        gym_package_dict = self.get_single_gym_package(company_id=self.env.company.id)
        if not gym_package_dict or not gym_package_dict.get("id"):
            # No valid package - skip this booking
            _logger.warning("Kiosk class check-in has no eligible gym package")
            return (False, False)

        # Set service package if not set
        if not booking.service_package_id:
            service_package = self.env["service.package"].browse(gym_package_dict["id"])
            booking.write({"service_package_id": service_package.id})

        origin_context = self._kiosk_package_usage_origin_context(
            member_checkin, "class"
        )
        booking.with_context(**origin_context)._mark_member_show_up(
            check_in_by="Kiosk", checkin_time=checkin_time
        )
        # Ordinary show-up is authoritative successful attendance but does not
        # deduct a package until end-of-class confirmation. Mark it through the
        # same locked helper without fabricating a package. If the schedule was
        # already completed, confirmation above already won and this is a no-op.
        booking.service_package_id._mark_and_evaluate_first_use(
            checkin_time, "class", member_checkin=member_checkin
        )

        return True

    @api.model
    def _kiosk_package_usage_origin_context(self, member_checkin, usage_type):
        return {
            "am_fitness_kiosk_member_checkin_id": member_checkin.id,
            "am_fitness_kiosk_first_usage_type": usage_type,
        }

    def _process_trainer_booking_checkin(self, booking, member_checkin, checkin_time):
        """
        Process check-in for a trainer booking.
        Returns: (was_processed: bool, package_usage or False)
        """
        # Check if already checked-in (states: checked_in, complete)
        already_checked_in = booking.state in ["checked_in", "complete"]

        if already_checked_in:
            return (False, False)

        # Validate PT package
        pt_package = self.get_single_pt_package(booking_date=booking.datetime_start)
        if not pt_package:
            _logger.warning("Kiosk PT check-in has no eligible PT package")
            return (False, False)

        # If this PT product/activity is configured to require a fitness package,
        # enforce that the member also has a valid fitness package before check-in.
        product_activity_id = False
        # Check PT product/template configuration instead of product.activity
        requires_fitness = False
        if pt_package.product_id:
            product_tmpl = pt_package.product_id.product_tmpl_id
            requires_fitness = getattr(
                product_tmpl, "required_fitness_package", False
            )

        if requires_fitness and not self.has_valid_gym_package(
            booking_date=booking.datetime_start.date(),
            peak_periods=False,
            company_id=self.env.company.id,
        ):
            _logger.warning(
                "Kiosk PT check-in requires an eligible fitness package"
            )
            return (False, False)

        # Create package usage directly (similar to _create_package_usage_if_needed)
        existing_usage = self.env["package.usage"].search(
            [
                ("partner_id", "=", self.id),
                ("start_datetime", "=", booking.datetime_start),
                ("end_datetime", "=", booking.datetime_end),
                ("trainer_id", "=", booking.trainer_id.id),
                ("state", "=", "used"),
            ],
            limit=1,
        )

        if not existing_usage:
            vals = booking._prepare_package_usage_vals()
            vals["qty"] = 1
            vals["service_package_id"] = pt_package.id
            package_usage = self.env["package.usage"].with_context(
                **self._kiosk_package_usage_origin_context(member_checkin, "pt")
            ).create(vals)
            package_usage.button_confirm()
        else:
            package_usage = existing_usage

        # Update booking state
        if not booking.member_checkin_time:
            booking.member_checkin_time = checkin_time
        if booking.state == "book":
            booking.state = "checked_in"

        return (True, package_usage)

    def _process_trainer_booking_checkin_with_gym(
        self, booking, member_checkin, checkin_time
    ):
        """
        Wrapper around _process_trainer_booking_checkin that, when the PT product
        is configured to require a fitness package, will also create fitness
        package usage so that:
          - A fitness package usage (is_fitness=True) is created/deducted
          - The kiosk result screen can show a 'GYM Entries' activity tile
        """
        # Determine if this PT product requires fitness package
        pt_package = self.get_single_pt_package(booking_date=booking.datetime_start)
        requires_fitness = False
        if pt_package and pt_package.product_id:
            product_tmpl = pt_package.product_id.product_tmpl_id
            requires_fitness = getattr(product_tmpl, "required_fitness_package", False)

        # Process PT booking check-in (deduct PT package if not already processed)
        processed, pt_package_usage = self._process_trainer_booking_checkin(
            booking, member_checkin, checkin_time
        )

        # If fitness is required, ensure same-day fitness usage exists and
        # ensure a gym entry log exists for UI display (without double-deducting).
        gym_entry_log = False
        fitness_package_usage = False

        if requires_fitness:
            gym_package_dict = self.get_single_gym_package(company_id=self.env.company.id)
            if gym_package_dict and gym_package_dict.get("id"):
                fitness_package = self.env["service.package"].browse(gym_package_dict["id"])

                # Create fitness package usage (qty=1) ONLY if none exists for the day.
                # This avoids double deduction and lets cancellation refund only what
                # this PT check-in actually created.
                deduction_date = (checkin_time + timedelta(hours=8)).date()
                existing_fitness_usage = self.env["package.usage"].search(
                    [
                        ("partner_id", "=", self.id),
                        ("company_code", "=", self.env.company.company_registry),
                        ("package_type", "=", "service"),
                        ("service_package_id", "=", fitness_package.id),
                        ("deduction_date", "=", deduction_date),
                        ("qty", "=", 1),
                        ("state", "in", ["used", "draft"]),
                    ],
                    limit=1,
                )

                if not existing_fitness_usage:
                    fitness_package_usage = fitness_package.with_context(
                        **self._kiosk_package_usage_origin_context(
                            member_checkin, "pt"
                        )
                    ).get_same_day_package_usage(deduction_datetime=checkin_time)
                    if (
                        fitness_package_usage
                        and "pt_booking_id" in fitness_package_usage._fields
                    ):
                        fitness_package_usage.pt_booking_id = booking.id

                    if (
                        fitness_package_usage
                        and getattr(fitness_package_usage, "state", False) == "draft"
                    ):
                        fitness_package_usage.button_confirm()
                else:
                    fitness_package_usage = False

                # Find an existing gym entry log for today, or create one.
                day_start_utc, day_end_utc = self._get_local_day_utc_bounds(checkin_time)
                gym_entry_log = self.env["gym.entry.log"].search(
                    [
                        ("partner_id", "=", self.id),
                        ("service_package_id", "=", fitness_package.id),
                        ("branch_id", "=", self.env.company.id),
                        ("entry_time", ">=", day_start_utc),
                        ("entry_time", "<", day_end_utc),
                    ],
                    order="entry_time desc",
                    limit=1,
                )
                if not gym_entry_log:
                    gym_entry_log = self.env["gym.entry.log"].create(
                        {
                            "partner_id": self.id,
                            "branch_id": self.env.company.id,
                            "service_package_id": fitness_package.id,
                            "entry_time": checkin_time,
                        }
                    )

        return processed, pt_package_usage, gym_entry_log, fitness_package_usage

    @api.model
    def _get_local_day_utc_bounds(self, reference_datetime):
        """Return UTC naive datetimes for the Singapore local day of a check-in."""
        sg_tz = pytz.timezone("Asia/Singapore")
        reference = reference_datetime or fields.Datetime.now()
        reference_utc = pytz.UTC.localize(reference) if reference.tzinfo is None else reference
        reference_local = reference_utc.astimezone(sg_tz)
        day_start_local = reference_local.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end_local = day_start_local + timedelta(days=1)
        return (
            day_start_local.astimezone(pytz.UTC).replace(tzinfo=None),
            day_end_local.astimezone(pytz.UTC).replace(tzinfo=None),
        )

    def _process_gym_usage_checkin(
        self, member_checkin, checkin_time, service_package=False
    ):
        """Process gym usage check-in when no activities found"""
        if not service_package:
            gym_package_dict = self.get_single_gym_package(
                company_id=self.env.company.id
            )
            if not gym_package_dict or not gym_package_dict.get("id"):
                return False
            service_package = self.env["service.package"].browse(
                gym_package_dict["id"]
            )

        # Check if deduction already done today (via gym.usage)
        day_start_utc, day_end_utc = self._get_local_day_utc_bounds(checkin_time)
        existing_gym_usage = self.env["gym.usage"].search(
            [
                ("partner_id", "=", self.id),
                ("service_package_id", "=", service_package.id),
                ("company_id", "=", self.env.company.id),
                ("create_date", ">=", day_start_utc),
                ("create_date", "<", day_end_utc),
                ("state", "=", "used"),
            ],
            limit=1,
        )

        # Deduct package entry if not already deducted today
        if not existing_gym_usage:
            gym_usage = self.env["gym.usage"].with_context(
                am_fitness_gym_usage_at=checkin_time,
                **self._kiosk_package_usage_origin_context(member_checkin, "gym"),
            ).create(
                {
                    "partner_id": self.id,
                    "service_package_id": service_package.id,
                    "state": "used",
                    "company_id": self.env.company.id,
                }
            )
            # gym.usage.create() automatically creates package usage

        # Always create gym entry log
        gym_entry_log = self.env["gym.entry.log"].create(
            {
                "partner_id": self.id,
                "branch_id": self.env.company.id,
                "service_package_id": service_package.id,
                "entry_time": checkin_time,
            }
        )

        return gym_entry_log

    def _build_checkin_response(
        self,
        class_bookings,
        trainer_bookings,
        gym_entry_log,
        window_start,
        window_end,
        partner_tz,
    ):
        """Build the JSON response format"""
        activities = []
        all_start_times = []
        all_end_times = []

        # Format time helper - format as '01:00PM'
        def format_time_12hour(dt, tz_name):
            if not dt:
                return ""
            tz = pytz.timezone(tz_name)
            dt_utc = pytz.UTC.localize(dt) if dt.tzinfo is None else dt
            dt_local = dt_utc.astimezone(tz)
            hour = dt_local.hour % 12
            if hour == 0:
                hour = 12
            period = "AM" if dt_local.hour < 12 else "PM"
            minute = str(dt_local.minute).zfill(2)
            hour_str = str(hour).zfill(2)  # Pad hour to 2 digits: '01' instead of '1'
            return f"{hour_str}:{minute}{period}"

        # Process class bookings
        for booking, was_processed in class_bookings:
            schedule = booking.class_schedule_id
            instructor = schedule.replacement_instructor_id or schedule.instructor_id

            start_time_str = format_time_12hour(
                booking.class_start_datetime, partner_tz
            )
            end_time_str = format_time_12hour(booking.class_end_datetime, partner_tz)

            activities.append(
                {
                    "name": schedule.class_id.name if schedule.class_id else "Class",
                    "instructor": instructor.name if instructor else "",
                    "start_time": start_time_str,
                    "end_time": end_time_str,
                    "spot": str(booking.spot) if booking.spot else "",
                    "type": "class",
                }
            )

            if booking.class_start_datetime:
                all_start_times.append(booking.class_start_datetime)
            if booking.class_end_datetime:
                all_end_times.append(booking.class_end_datetime)

        # Process trainer bookings
        for booking, was_processed in trainer_bookings:
            start_time_str = format_time_12hour(booking.datetime_start, partner_tz)
            end_time_str = format_time_12hour(booking.datetime_end, partner_tz)

            activities.append(
                {
                    "name": "Personal Training",
                    "instructor": booking.trainer_id.name if booking.trainer_id else "",
                    "start_time": start_time_str,
                    "end_time": end_time_str,
                    "spot": "",  # No spot for PT
                    "type": "pt",
                }
            )

            if booking.datetime_start:
                all_start_times.append(booking.datetime_start)
            if booking.datetime_end:
                all_end_times.append(booking.datetime_end)

        # Add gym entry if applicable
        if gym_entry_log:
            activities.append(
                {
                    "name": "GYM Entries",
                    "type": "gym",
                }
            )

        # Calculate timeblock range
        if all_start_times and all_end_times:
            earliest_start = min(all_start_times)
            latest_end = max(all_end_times)
            # Adjust with buffer
            timeblock_start_dt = pytz.UTC.localize(earliest_start).astimezone(
                pytz.timezone(partner_tz)
            ) - timedelta(minutes=TIME_BLOCK_BUFFER_MINUTES)
            timeblock_end_dt = pytz.UTC.localize(latest_end).astimezone(
                pytz.timezone(partner_tz)
            )
        else:
            # Use window boundaries
            timeblock_start_dt = window_start
            timeblock_end_dt = window_end

        timeblock_start = format_time_12hour(
            timeblock_start_dt.astimezone(pytz.UTC).replace(tzinfo=None), partner_tz
        )
        timeblock_end = format_time_12hour(
            timeblock_end_dt.astimezone(pytz.UTC).replace(tzinfo=None), partner_tz
        )

        return {
            "success": True,
            "result": {
                "member_name": self.name,
                'declaration': self.declaration_form_signed,
                "membership_id": self.membership or "",
                "partner_id": self.id,
                "timeblock_start": timeblock_start,
                "timeblock_end": timeblock_end,
                "activities": activities,
            },
        }
