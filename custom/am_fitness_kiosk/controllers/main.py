import json
import logging
import uuid

from psycopg2 import OperationalError

from odoo import http, _
from odoo.exceptions import AccessError
from odoo.http import request


_logger = logging.getLogger(__name__)


class FitnessKioskController(http.Controller):
    _RETRY_ENV_PREFIX = "am_fitness_kiosk.serialization_retry."
    _PUBLIC_REQUEST_ID_LENGTH = 36
    KIOSK_TEST_ERROR_MESSAGES = {
        1: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        2: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        3: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        4: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        5: "System error detected. Please contact the front desk for assistance.",
        6: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        7: "QR Code is invalid or has expired. Please generate a new QR code using the mobile app.",
        8: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        9: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        10: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        11: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        12: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        13: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        14: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        15: "There is no valid package for entry. Please contact the front desk for assistance.",
        16: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        17: "Invalid QR Code. Please generate a valid QR code using the mobile app.",
        18: "QR Code is invalid or has expired. Please generate a new QR code using the mobile app.",
        19: "Please generate the QR code when you are near the kiosk.",
        20: "Please generate the QR code when you are near the kiosk.",
        21: "Member details could not be found. Please contact the front desk for assistance.",
        22: "Member details could not be found. Please contact the front desk for assistance.",
        23: "Please generate the QR code when you are near the kiosk.",
        24: "Member details could not be found. Please contact the front desk for assistance.",
        25: "There is no valid package for entry. Please contact the front desk for assistance.",
        26: "System error detected. Please contact the front desk for assistance.",
        27: "System error detected. Please contact the front desk for assistance.",
        28: "There is no valid package for entry. Please contact the front desk for assistance.",
        29: "System error detected. Please contact the front desk for assistance.",
        30: "System error detected. Please contact the front desk for assistance.",
    }

    def _safe_public_checkin_failure(self):
        return {
            "checkin_id": False,
            "status": "failed",
            "message": _("Unable to process kiosk request."),
        }

    def _get_company_from_registry(self, company_registry):
        registry = (company_registry or "").strip()
        if not registry:
            return request.env["res.company"].sudo().browse()
        return request.env["res.company"].sudo().search(
            [
                ("company_registry", "=", registry),
                ("active", "=", True),
            ],
            limit=1,
        )

    def _get_public_user_id(self):
        return request.env.ref("base.public_user", raise_if_not_found=False).id

    def _is_kiosk_test_route_enabled(self):
        enabled = request.env["ir.config_parameter"].sudo().get_param(
            "am_fitness_kiosk.enable_public_test_routes",
            "False",
        )
        return str(enabled).lower() in ("1", "true", "yes", "on")

    def _reset_kiosk_session(self, company):
        dbname = request.session.db
        request.session.logout(keep_db=True)
        request.session.db = dbname
        request.session["am_fitness_kiosk_company_id"] = company.id
        request.session["am_fitness_kiosk_company_registry"] = company.company_registry

    def _validate_kiosk_session(self, company_registry):
        company = self._get_company_from_registry(company_registry)
        if not company:
            raise AccessError(_("Invalid kiosk branch."))

        session_company_id = request.session.get("am_fitness_kiosk_company_id")
        session_registry = request.session.get("am_fitness_kiosk_company_registry")
        if session_company_id != company.id or session_registry != company.company_registry:
            raise AccessError(_("Kiosk session is not valid for this branch."))

        return company

    def _kiosk_model(self, model_name, company):
        return (
            request.env[model_name]
            .sudo()
            .with_company(company)
            .with_context(
                allowed_company_ids=[company.id],
                force_company=company.id,
                am_fitness_kiosk_company_id=company.id,
                am_fitness_kiosk_company_registry=company.company_registry,
            )
        )

    def _company_info(self, company):
        logo_url = "/web/binary/company_logo?company=%s" % company.id
        return {
            "id": company.id,
            "name": company.name,
            "company_registry": company.company_registry,
            "logo_url": logo_url,
            "logo_web_url": logo_url,
        }

    def _prepare_action_checkin_retry(self, kwargs, environ=None):
        """Replace public retry claims with request-lifetime server state."""
        kwargs = dict(kwargs or {})
        kwargs.pop("_kiosk_serialization_retry", None)
        kwargs.pop("_kiosk_retry_started_at", None)
        kwargs.pop("_kiosk_retry_marker", None)
        request_id = (kwargs.get("request_id") or "").strip()
        if not request_id:
            kwargs["_kiosk_serialization_retry"] = False
            kwargs["_kiosk_retry_marker"] = False
            return kwargs

        environ = (
            environ
            if environ is not None
            else request.httprequest.environ
        )
        marker_key = self._RETRY_ENV_PREFIX + request_id
        marker = environ.get(marker_key)
        is_retry = marker is not None
        if marker is None:
            marker = {}
            environ[marker_key] = marker
        kwargs["_kiosk_serialization_retry"] = is_retry
        kwargs["_kiosk_retry_marker"] = marker
        return kwargs

    def _dispatch_public_partner_method(
        self, partner_model, method, args, kwargs, environ=None
    ):
        try:
            if method == "action_check_in":
                if len(args) != 4:
                    return self._safe_public_checkin_failure()
                args = list(args)
                token = args[0]
                request_id = args.pop()
                if (
                    not isinstance(token, str)
                    or not token.startswith("kq.")
                    or len(request_id or "") != self._PUBLIC_REQUEST_ID_LENGTH
                ):
                    return self._safe_public_checkin_failure()
                try:
                    canonical_request_id = str(uuid.UUID(request_id))
                except (AttributeError, TypeError, ValueError):
                    return self._safe_public_checkin_failure()
                if request_id != canonical_request_id:
                    return self._safe_public_checkin_failure()
                kwargs = dict(kwargs, request_id=canonical_request_id)
                kwargs = self._prepare_action_checkin_retry(
                    kwargs, environ=environ
                )
                if hasattr(partner_model, "with_context"):
                    partner_model = partner_model.with_context(
                        _am_fitness_kiosk_public_response=True,
                        _am_fitness_kiosk_public_request=True,
                    )
            result = getattr(partner_model, method)(*args, **kwargs)
            if method == "kiosk_decrypt_qr_payload":
                data = (result or {}).get("decrypted_data") or {}
                return {
                    "success": bool((result or {}).get("success")),
                    "decrypted_data": {
                        "latitude": data.get("latitude"),
                        "longitude": data.get("longitude"),
                    } if (result or {}).get("success") else False,
                    "error": (result or {}).get("error"),
                }
            if method == "action_check_in" and set(result or {}) != {
                "checkin_id",
                "status",
                "message",
            }:
                return self._safe_public_checkin_failure()
            return result
        except AccessError as error:
            if method == "action_check_in":
                return self._safe_public_checkin_failure()
            return {"success": False, "error": str(error)}
        except OperationalError:
            raise
        except Exception as error:
            _logger.error(
                "Public kiosk RPC failed (%s)", type(error).__name__
            )
            if method == "action_check_in":
                return self._safe_public_checkin_failure()
            return {"success": False, "error": _("Unable to process kiosk request.")}

    def _render_public_kiosk(self, company, test_error=False, test_results=False):
        company_info = self._company_info(company)
        payload = {
            "registry": company.company_registry,
            "company": company_info,
        }
        if test_error:
            payload["test_error"] = test_error
        if test_results:
            payload["test_results"] = True

        return request.render(
            "am_fitness_kiosk.public_kiosk_page",
            {
                "company": company,
                "kiosk_payload_json": json.dumps(payload),
            },
        )

    @http.route('/amore/kiosk/<string:company_registry>', type='http', auth='public', website=False)
    def open_public_kiosk(self, company_registry, **kw):
        """Open the public company-specific kiosk without reusing logged-in sessions."""
        company = self._get_company_from_registry(company_registry)
        if not company:
            return request.not_found()

        if request.session.uid and request.session.uid != self._get_public_user_id():
            self._reset_kiosk_session(company)
        else:
            request.session["am_fitness_kiosk_company_id"] = company.id
            request.session["am_fitness_kiosk_company_registry"] = company.company_registry

        return self._render_public_kiosk(company)

    @http.route('/amore/kiosk/<string:company_registry>/test-error/<int:error_code>', type='http', auth='public', website=False)
    def open_public_kiosk_test_error(self, company_registry, error_code, **kw):
        """Open the public kiosk and show a documented test error popup."""
        if not self._is_kiosk_test_route_enabled():
            return request.not_found()

        company = self._get_company_from_registry(company_registry)
        if not company:
            return request.not_found()

        if error_code not in self.KIOSK_TEST_ERROR_MESSAGES:
            return request.not_found()

        if request.session.uid and request.session.uid != self._get_public_user_id():
            self._reset_kiosk_session(company)
        else:
            request.session["am_fitness_kiosk_company_id"] = company.id
            request.session["am_fitness_kiosk_company_registry"] = company.company_registry

        message = "%s [Code: %s]" % (self.KIOSK_TEST_ERROR_MESSAGES[error_code], error_code)
        return self._render_public_kiosk(
            company,
            {
                "title": _("Unable to scan QR code"),
                "message": message,
            },
        )

    @http.route('/amore/kiosk/<string:company_registry>/test-results', type='http', auth='public', website=False)
    def open_public_kiosk_test_results(self, company_registry, **kw):
        """Open the public kiosk directly on the sample check-in result screen."""
        if not self._is_kiosk_test_route_enabled():
            return request.not_found()

        company = self._get_company_from_registry(company_registry)
        if not company:
            return request.not_found()

        if request.session.uid and request.session.uid != self._get_public_user_id():
            self._reset_kiosk_session(company)
        else:
            request.session["am_fitness_kiosk_company_id"] = company.id
            request.session["am_fitness_kiosk_company_registry"] = company.company_registry

        return self._render_public_kiosk(company, test_results=True)

    @http.route(
        "/amore/kiosk/<string:company_registry>/rpc",
        type="json",
        auth="public",
        csrf=False,
        website=False,
    )
    def public_kiosk_rpc(self, company_registry, model=None, method=None, args=None, kwargs=None, **kw):
        """Small allowlisted public RPC bridge for the anonymous kiosk shell."""
        try:
            company = self._validate_kiosk_session(company_registry)
        except AccessError as error:
            if model == "res.partner" and method == "action_check_in":
                return self._safe_public_checkin_failure()
            return {"success": False, "error": str(error)}

        args = args or []
        kwargs = kwargs or {}

        if model == "res.users" and method == "get_current_company_info":
            return self._company_info(company)

        if model == "res.partner" and method == "search_read":
            # The public kiosk has no logged-in operator/member user.
            return []

        allowed_partner_methods = {
            "kiosk_decrypt_qr_payload",
            "action_check_in",
        }
        if model == "res.partner" and method in allowed_partner_methods:
            partner_model = self._kiosk_model("res.partner", company)
            return self._dispatch_public_partner_method(
                partner_model, method, args, kwargs
            )

        return {
            "success": False,
            "error": _("This kiosk operation is not allowed."),
        }
