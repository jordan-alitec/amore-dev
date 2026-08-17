# -*- coding: utf-8 -*-

import json
import logging
import hashlib
from datetime import datetime, timedelta, date
from dateutil.relativedelta import relativedelta

from odoo import http, fields
from odoo.http import request
from odoo.exceptions import ValidationError, UserError, AccessError


_logger = logging.getLogger(__name__)

def api_authenticate(func):
    """
    Decorator for API authentication using Authorization header
    """
    def wrapper(self, *args, **kwargs):
        # Get Authorization header
        auth_header = request.httprequest.headers.get('Authorization', '')
        
        if not auth_header.startswith('Basic '):
            return self._error_response("API key required in Authorization header", 401)
        
        # Extract API key
        api_key = auth_header[6:]  # Remove 'Basic ' prefix
        
        if not api_key:
            return self._error_response("API key required in Authorization header", 401)
        
        # Validate API key
        api_key_model = request.env['api.key'].sudo()
        user, message = api_key_model.validate_api_key(
            api_key, 
            request.httprequest.remote_addr
        )
        
        if not user:
            return self._error_response(message, 401)
        
        # Set user context
        request.env = request.env(user=user)
        
        # Log the request (start time)
        start_time = datetime.now()
        request.start_time = start_time
        
        try:
            # Execute the actual controller method
            result = func(self, *args, **kwargs)
            
            # Log successful request
            self._log_request(
                api_key_model.search([('user_id', '=', user.id)], limit=1).id,
                request.httprequest.path,
                request.httprequest.method,
                200,
                success=True,
                response_time_ms=(datetime.now() - start_time).total_seconds() * 1000
            )
            
            return result
            
        except Exception as e:
            # Log failed request
            error_msg = str(e)
            self._log_request(
                api_key_model.search([('user_id', '=', user.id)], limit=1).id,
                request.httprequest.path,
                request.httprequest.method,
                500,
                success=False,
                error_message=error_msg,
                response_time_ms=(datetime.now() - start_time).total_seconds() * 1000
            )
            
            return self._error_response(f"Internal server error: {error_msg}", 500)
    
    return wrapper

class AmoreApiController(http.Controller):
    """
    Main API Controller for Amore Mobile API (STATIC EXAMPLES ONLY)
    """

    def _success_response(self, data=None, message="Success"):
        response = {
            'success': True,
            'message': message,
            'timestamp': datetime.now().timestamp()
        }
        if data:
            response.update(data)
        return response

    def _error_response(self, message, code=400):
        return {
            'success': False,
            'error': message,
            'code': code,
            'timestamp': datetime.now().timestamp()
        }

    def _get_config_int(self, key, default):
        raw_value = (request.env['ir.config_parameter'].sudo().get_param(key) or '').strip()
        try:
            value = int(raw_value)
            return value if value >= 0 else default
        except (TypeError, ValueError):
            return default

    def _get_mobile_api_redis_client(self):
        """
        Build Redis client for mobile API rate limiting.
        Reuses existing Redis connection params used by kiosk features.
        """
        try:
            import redis
        except Exception:
            _logger.warning("redis package not available; skipping member rate limit")
            return None

        params = request.env['ir.config_parameter'].sudo()
        host = params.get_param('am_kiosk_qr.redis_host', 'localhost') or 'localhost'
        port_raw = params.get_param('am_kiosk_qr.redis_port', '6379') or '6379'
        db_raw = params.get_param('am_kiosk_qr.redis_db', '0') or '0'
        password = params.get_param('am_kiosk_qr.redis_password', '') or None

        try:
            port = int(port_raw)
        except (TypeError, ValueError):
            port = 6379
        try:
            db = int(db_raw)
        except (TypeError, ValueError):
            db = 0

        try:
            client = redis.Redis(
                host=host,
                port=port,
                db=db,
                password=password,
                socket_connect_timeout=2,
                socket_timeout=2,
                health_check_interval=30,
            )
            client.ping()
            return client
        except Exception as e:
            _logger.warning("Redis unavailable for mobile API rate limit: %s", e)
            return None

    def _extract_member_identifier_for_rate_limit(self):
        """
        Extract member identifier from JSON body, form data, or query params.
        Applies aliases: member_id / membership_id / m.
        """
        keys = ('member_id', 'membership_id', 'm')

        try:
            if isinstance(request.jsonrequest, dict):
                for key in keys:
                    value = request.jsonrequest.get(key)
                    if value:
                        return str(value).strip()
        except Exception:
            pass

        try:
            raw_data = request.httprequest.data
            if raw_data:
                parsed = json.loads(raw_data)
                if isinstance(parsed, dict):
                    for key in keys:
                        value = parsed.get(key)
                        if value:
                            return str(value).strip()
        except Exception:
            pass

        try:
            params = request.params or {}
            for key in keys:
                value = params.get(key)
                if value:
                    return str(value).strip()
        except Exception:
            pass

        return False

    def _enforce_member_rate_limit(self):
        """
        Global member-scoped rate limiter.
        Returns an error response dict when request must be throttled, else None.
        """
        config = request.env['ir.config_parameter'].sudo()

        enabled_raw = config.get_param('am_mobile_api.member_rate_limit_enabled', 'False')
        enabled = str(enabled_raw).lower() in ('1', 'true', 'yes', 'on')
        if not enabled:
            return None

        member_id = self._extract_member_identifier_for_rate_limit()
        if not member_id:
            return None

        client = self._get_mobile_api_redis_client()
        if client is None:
            return None

        try:
            max_requests = int(config.get_param('am_mobile_api.member_rate_limit_requests', '5') or 5)
        except (TypeError, ValueError):
            max_requests = 5
        try:
            window_seconds = int(config.get_param('am_mobile_api.member_rate_limit_window_seconds', '1') or 1)
        except (TypeError, ValueError):
            window_seconds = 1
        try:
            retry_seconds = int(config.get_param('am_mobile_api.member_rate_limit_retry_seconds', '3') or 3)
        except (TypeError, ValueError):
            retry_seconds = 3

        max_requests = max(1, min(max_requests, 500))
        window_seconds = max(1, min(window_seconds, 60))
        retry_seconds = max(1, min(retry_seconds, 30))

        member_hash = hashlib.sha1(member_id.encode('utf-8')).hexdigest()[:16]
        cooldown_key = f"am_mobile_api:rl:cd:{member_hash}"
        counter_key = f"am_mobile_api:rl:cnt:{member_hash}"

        try:
            ttl = client.ttl(cooldown_key)
            if ttl and ttl > 0:
                return {
                    "success": False,
                    "error": f"Too many requests. Please wait {retry_seconds} seconds before trying again.",
                    "retry": retry_seconds,
                    "code": 429,
                }

            count = client.incr(counter_key)
            if count == 1:
                client.expire(counter_key, window_seconds)

            if count > max_requests:
                client.setex(cooldown_key, retry_seconds, "1")
                _logger.warning(
                    "Mobile API rate-limited member=%s endpoint=%s count=%s/%s window=%ss retry=%ss",
                    member_hash,
                    request.httprequest.path,
                    count,
                    max_requests,
                    window_seconds,
                    retry_seconds,
                )
                return {
                    "success": False,
                    "error": f"Too many requests. Please wait {retry_seconds} seconds before trying again.",
                    "retry": retry_seconds,
                    "code": 429,
                }
        except Exception as e:
            _logger.warning("Rate-limit check failed, request allowed: %s", e)
            return None

        return None

    def _log_request(self, api_key_id, endpoint, method, status_code, 
                    success=True, error_message=None, response_time_ms=0):
        """Log API request"""
        try:
            request.env['api.request.log'].sudo().log_request(
                api_key_id=api_key_id,
                endpoint=endpoint,
                method=method,
                status_code=status_code,
                response_time_ms=response_time_ms,
                success=success,
                error_message=error_message,
                request_ip=request.httprequest.remote_addr,
                user_agent=request.httprequest.headers.get('User-Agent'),
                request_data=json.dumps(request.jsonrequest) if request.jsonrequest else None
            )
        except Exception as e:
            _logger.error(f"Failed to log API request: {e}")

    def _get_partner_by_membership(self, membership_id):
        """Get partner by membership ID"""
        partner = request.env['res.partner'].sudo().search([
            ('membership', '=', membership_id)
        ], limit=1)
        
        if not partner:
            raise ValidationError(f"Member with ID {membership_id} not found")
        
        return partner

    def _format_partner_data(self, partner):
        """Format partner data for API response"""
        return {
            'membership_id': partner.membership_id,
            'name': partner.name,
            'email': partner.email,
            'mobile': partner.mobile,
            'phone': partner.phone,
            'birthdate': partner.birthdate.strftime('%Y-%m-%d') if partner.birthdate else None,
            'gender': partner.gender,
            'street': partner.street,
            'city': partner.city,
            'state': partner.state_id.name if partner.state_id else None,
            'country': partner.country_id.name if partner.country_id else None,
            'zip': partner.zip,
            # 'nric': partner.nric,
            'membership_status': partner.membership_status,
            'branch_id': partner.branch_id.id if partner.branch_id else None,
            'branch_name': partner.branch_id.name if partner.branch_id else None,
        }

    def _format_package_data(self, package):
        """Format package data for API response"""

        price = package.list_price
        currency = package.currency_id
        partner = self.env.user.partner_id  # or specific customer if available

        taxes = package.taxes_id.compute_all(
            price,
            currency=currency,
            quantity=1.0,
            product=package,
            partner=partner
        )

        price_with_tax = taxes['total_included']

        return {
            'id': package.id,
            'name': package.name,
            'description': package.description or '',
            'type': package.am_type,
            'division': package.division,
            'price': float(price_with_tax),
            'sessions': package.package_qty,
            'validity_start_date': package.start_date,
            'validity_end_date': package.end_date,
            'branch_ids': package.sale_company_ids.ids,
            'branch_names': package.sale_company_ids.mapped('name'),
        }

    def _format_class_booking(self, booking):
        """Format class booking data for API response"""
        return {
            'id': booking.id,
            'class_name': booking.class_schedule_id.name if booking.class_schedule_id else '',
            'start_datetime': booking.start_datetime.strftime('%Y-%m-%d %H:%M:%S') if booking.start_datetime else None,
            'end_datetime': booking.end_datetime.strftime('%Y-%m-%d %H:%M:%S') if booking.end_datetime else None,
            'location': booking.class_schedule_id.location if booking.class_schedule_id else '',
            'instructor': booking.class_schedule_id.instructor_id.name if booking.class_schedule_id and booking.class_schedule_id.instructor_id else '',
            'state': booking.state,
            'booking_date': booking.create_date.strftime('%Y-%m-%d %H:%M:%S'),
            'branch': booking.branch_id.name if booking.branch_id else '',
            'can_cancel': booking.state in ['booked', 'waiting_list'],
        }

    def _format_trainer_booking(self, booking):
        """Format trainer booking data for API response"""
        return {
            'id': booking.id,
            'trainer_name': booking.trainer_id.name if booking.trainer_id else '',
            'start_datetime': booking.start_datetime.strftime('%Y-%m-%d %H:%M:%S') if booking.start_datetime else None,
            'end_datetime': booking.end_datetime.strftime('%Y-%m-%d %H:%M:%S') if booking.end_datetime else None,
            'location': booking.location or '',
            'activity_type': booking.activity_type_id.name if booking.activity_type_id else '',
            'state': booking.state,
            'booking_date': booking.create_date.strftime('%Y-%m-%d %H:%M:%S'),
            'branch': booking.branch_id.name if booking.branch_id else '',
            'can_cancel': booking.state in ['booked'],
            'notes': booking.notes or '',
        }

    def _check_api_key(self):
        """Check API key from Authorization header against configured key"""
        auth_header = request.httprequest.headers.get('Authorization', '')
        _logger.warning(f"\n\nauth_header: {auth_header}")
        if not auth_header.startswith('Basic '):
            return {
                'success': False,
                'error': 'Invalid Authorization header format',
                'code': 401,
                'timestamp': datetime.now().timestamp()
            }
        
        # Get API key from header
        provided_key = auth_header[6:]  # Remove 'Basic ' prefix
        
        # Get configured API key
        configured_key = request.env['ir.config_parameter'].sudo().get_param('am_mobile_api.api_key')
        if not configured_key:
            return {
                'success': False,
                'error': 'Mobile API key not configured',
                'code': 401,
                'timestamp': datetime.now().timestamp()
            }
    
        if provided_key != configured_key:
            return {
                'success': False,
                'error': 'Invalid API key',
                'code': 401,
                'timestamp': datetime.now().timestamp()
            }
            
        # Set Mobile Bot user (must be a singleton and non-empty)
        mobile_bot = request.env.ref('am_mobile_api.user_mobile_bot', raise_if_not_found=False)
        if not mobile_bot or not mobile_bot.exists():
            return {
                'success': False,
                'error': 'Mobile Bot user not found',
                'code': 500,
                'timestamp': datetime.now().timestamp()
            }

        employee = request.env['hr.employee'].sudo().search([('user_id', '=', mobile_bot.id)], limit=1)
        if not employee:
            return {
                'success': False,
                'error': 'Employee not found',
                'code': 500,
                'timestamp': datetime.now().timestamp()
            }

        # Properly update the request environment with the mobile bot user
        request.update_env(user=mobile_bot)
        # Attach employee on the request for downstream use if needed
        request.env.employee_id = employee.id

        rate_limit_error = self._enforce_member_rate_limit()
        if rate_limit_error:
            return rate_limit_error
        return None 

    # ============================================================================
    # API ENDPOINTS
    # ============================================================================

    # --- MEMBER ENDPOINTS ---
    @http.route('/amore/api/members', type='json', auth='none', methods=['POST'], csrf=False)
    def register_member(self, **post):
        """Register new member with minimal required fields:
        {
            "name": "John Doe",
            "email": "john@example.com",
            "mobile": "12345678",
            "birthdate": "1990-01-01",
            "branch_code": "CENTRAL",
            "referral": "NMCEXISTING01"
        }
        Optional referral: introducer's membership_id (Char), or {"membership_id": "..."}.
        """
        err = self._check_api_key()
        if err: return err
        
        try:
            # Get body parameters
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")

            # Validate date format
            try:
                if 'birthdate' in params:
                    datetime.strptime(params['birthdate'], '%Y-%m-%d')
            except ValueError:
                return self._error_response("Invalid birthdate format. Use YYYY-MM-DD")

            # Create member using helper method
            partner = request.env['res.partner'].sudo().api_create_member(params)
            
            # Return minimal response
            return {
                'success': True,
                'member': {
                    'membership_id': partner.membership,
                    'name': partner.name,
                    'email': partner.email,
                    'mobile': partner.mobile,
                    'birthdate': partner.birthdate.strftime('%Y-%m-%d') if partner.birthdate else None,
                    'branch_code': partner.branch_code,
                },
                'message': 'Member registered successfully'
            }
            
        except ValueError as e:
            return self._error_response(str(e))
        except Exception as e:
            _logger.error("Member registration failed: %s", str(e))
            return self._error_response("Member registration failed", 500)

    @http.route('/amore/api/members/profile', type='http', auth='none', methods=['GET'], csrf=False)
    def get_member_profile(self, **kw):
        """Get member profile"""
        err = self._check_api_key()
        if err: return err
        
        try:
            # Get membership ID from query params
            membership_id = request.params.get('membership_id')
            if not membership_id:
                return request.make_json_response(self._error_response("membership_id is required"))

            # Find member
            partner = request.env['res.partner'].sudo().search([
                ('membership', '=', membership_id)
            ], limit=1)
            
            if not partner:
                return request.make_json_response(self._error_response("Member not found", 404))
            
            return request.make_json_response({
                'success': True,
                'member': partner.format_member_data()
            })
            
        except Exception as e:
            _logger.error("Failed to get member profile: %s", str(e))
            return request.make_json_response(self._error_response("Failed to get member profile", 500))

    @http.route('/amore/api/members/profile', type='json', auth='none', methods=['POST'], csrf=False)
    def update_member_profile(self, **post):
        """Update member profile.

        Optional referral (introducer membership_id, same as register): only applied if introducer_id is
        not yet set; if an introducer already exists, referral in the payload is ignored.
        """
        err = self._check_api_key()
        if err: return err
        
        try:
            # Get body parameters
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")
            
            # Get membership ID from body
            membership_id = params.get('membership_id')
            if not membership_id:
                return self._error_response("membership_id is required")

            # Find member
            partner = request.env['res.partner'].sudo().search([
                ('membership', '=', membership_id)
            ], limit=1)
            
            if not partner:
                return self._error_response("Member not found", 404)
            
            # Update profile using helper method
            partner.api_update_profile(params)
            
            return {
                'success': True,
                'member': partner.format_member_data(),
                'message': 'Profile updated successfully'
            }
            
        except ValueError as e:
            return self._error_response(str(e))
        except Exception as e:
            _logger.error("Profile update failed: %s", str(e))
            return self._error_response("Profile update failed", 500)

    @http.route('/amore/api/members/profile-picture', type='http', auth='none', methods=['GET'], csrf=False)
    def get_profile_picture(self, **kw):
        """Get member profile picture by membership_id.
        
        Query parameters:
            membership_id: Required. The membership ID of the member.
        
        Returns profile_picture_base64 (or null if no picture).
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err)
        
        try:
            membership_id = request.params.get('membership_id')
            if not membership_id:
                return request.make_json_response(self._error_response("membership_id is required"))
            
            partner = request.env['res.partner'].sudo().search([
                ('membership', '=', membership_id)
            ], limit=1)
            
            if not partner:
                return request.make_json_response(self._error_response("Member not found", 404))
            
            # image_1920 is where upload stores the picture
            picture_base64 = partner.image_1920.decode('utf-8') if partner.image_1920 else None
            
            return request.make_json_response({
                'success': True,
                'membership_id': membership_id,
                'profile_picture_base64': picture_base64,
            })
            
        except Exception as e:
            _logger.error("Get profile picture failed: %s", str(e))
            return request.make_json_response(self._error_response("Get profile picture failed", 500))

    @http.route('/amore/api/members/profile-picture', type='json', auth='none', methods=['POST'], csrf=False)
    def upload_profile_picture(self, **post):
        """Upload member profile picture"""
        err = self._check_api_key()
        if err: return err
        
        try:
            # Get body parameters
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")
            
            # Get required fields
            membership_id = params.get('membership_id')
            picture_data = params.get('profile_picture_base64')
            
            if not membership_id:
                return self._error_response("membership_id is required")
            if not picture_data:
                return self._error_response("profile_picture_base64 is required")
            
            # Find member
            partner = request.env['res.partner'].sudo().search([
                ('membership', '=', membership_id)
            ], limit=1)
            
            if not partner:
                return self._error_response("Member not found", 404)
            
            # Update picture using helper method
            partner.api_update_profile_picture(picture_data)
            
            return {
                'success': True,
                'message': 'Profile picture updated successfully'
            }
            
        except ValueError as e:
            return self._error_response(str(e))
        except Exception as e:
            _logger.error("Profile picture update failed: %s", str(e))
            return self._error_response("Profile picture update failed", 500)

    @http.route('/amore/api/members/declaration-form-check', type='http', auth='none', methods=['GET'], csrf=False)
    def declaration_form_check(self, **kw):
        """Check declaration form status for a member
        
        Query parameters:
            membership_id: Required. The membership ID of the member
        """
        err = self._check_api_key()
        if err: 
            return request.make_json_response(err)
        
        try:
            # Get membership ID from query params
            membership_id = request.params.get('membership_id')
            if not membership_id:
                return request.make_json_response(
                    self._error_response("membership_id is required", 400)
                )
            
            # Find member
            partner = request.env['res.partner'].sudo().search([
                ('membership', '=', membership_id)
            ], limit=1)
            
            if not partner:
                return request.make_json_response(
                    self._error_response("Member not found", 404)
                )
            
            # Get declaration form status
            signed_declaration = partner.declaration_form_signed if hasattr(partner, 'declaration_form_signed') else False
            
            # Prepare response
            if signed_declaration:
                message = "Member has signed the declaration form."
                status = "signed"
            else:
                message = "Member has not signed the declaration form."
                status = "unsigned"
            
            return request.make_json_response({
                "success": True,
                "signed_declaration": signed_declaration,
                "status": status,
                "membership_id": membership_id,
                "message": message
            })
            
        except Exception as e:
            _logger.error("Failed to check declaration form status: %s", str(e))
            return request.make_json_response(
                self._error_response("Failed to check declaration form status", 500)
            )

    # --- WELLNESS SERVICES ---
    @http.route('/amore/api/wellness-services/available-therapists', type='http', auth='none', methods=['GET'], csrf=False)
    def available_therapists(self, **kw):
        err = self._check_api_key()
        if err:
            return err
        branch_code = kw.get('branch_code')
        if not branch_code:
            return request.make_json_response(self._error_response('branch_code is required'), status=400)
        company = request.env['res.company'].sudo().search([
            ('company_registry', '=', branch_code)
        ], limit=1)
        if not company:
            return request.make_json_response(
                self._error_response(f'Branch not found for branch_code: {branch_code}'),
                status=404
            )
        domain = [
            ('company_id', '=', company.id),
            ('job_id', '!=', False),
            '|',
            ('job_id.is_therapist', '=', True),
            ('job_id.is_body_therapist', '=', True),
        ]
        therapists = request.env['hr.employee'].sudo().search(domain)
        return request.make_json_response({
            "success": True,
            "available_therapists": [{"id": t.id, "name": t.name} for t in therapists]
        })

    @http.route('/amore/api/wellness-services/available-service', type='http', auth='none', methods=['GET'], csrf=False)
    def get_available_services(self, **kw):
        """Get available wellness service categories"""
        err = self._check_api_key()
        if err: return err
        
        try:
            # Get all active wellness services
            services = request.env['product.activity.type'].sudo().search([
                ('is_mobile_bookable', '=', True),
            ])
            
            # Format response
            available_services = [{
                'id': service.id,
                'code': service.code,
                'name': service.name,
            } for service in services]
            
            return request.make_json_response({
                'success': True,
                'available_services': available_services
            })
            
        except Exception as e:
            return self._error_response(f"Failed to retrieve available services: {str(e)}", 500)

    @http.route('/amore/api/wellness-services/book', type='json', auth='none', methods=['POST'], csrf=False)
    def book_wellness_service(self, **post):
        """Book a wellness service using JSON body parameters.
        date_end is always computed from date_start + category duration (service_id); any date_end in the request is ignored.
        """
        err = self._check_api_key()
        if err:
            return err
        try:
            # Get body parameters from request.jsonrequest
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")

            # Validate required fields
            required_fields = ['membership_id', 'therapist_id', 'date_start', 'service_id']
            for field in required_fields:
                if not params.get(field):
                    return self._error_response(f"Missing required field: {field}")

            # Get service category for duration (used when date_end is omitted)
            service_id = params.get('service_id')
            category = request.env['product.activity.type'].sudo().browse(service_id)
            if not category.exists():
                return self._error_response("Service category not found", 404)

            # Convert date_start and compute date_end from category duration (duration is in hours on product.activity.type)
            try:
                date_start = datetime.strptime(params['date_start'], '%Y-%m-%dT%H:%M:%S')
            except ValueError:
                return self._error_response("Invalid date_start format. Use YYYY-MM-DDTHH:MM:SS")

            duration_hours = category.duration or 1
            if duration_hours <= 0:
                return self._error_response("Service category has no duration configured")
            date_end = date_start + timedelta(hours=duration_hours)

            if date_end <= date_start:
                return self._error_response("End time must be after start time")

            # Get member
            partner = request.env['res.partner'].sudo().search([
                ('membership', '=', params.get('membership_id'))
            ], limit=1)
            if not partner:
                return self._error_response("Member not found", 404)

            booking_date = date_start.date()
            current_package = partner._get_current_wellness_service_package(booking_date=booking_date)
            if not current_package or not partner._wellness_package_allows_booking_category(
                category,
                booking_date=booking_date,
            ):
                return self._error_response(
                    "No valid package found. Kindly contact the front desk for further assistance",
                    400,
                )

            # Create booking wizard
            wizard_vals = {
                'partner_id': partner.id,
                'therapist_id': params['therapist_id'],
                'datetime_start': date_start,
                'datetime_end': date_end,
                'booking_date': booking_date,
                'category_id': params['service_id'],
                'remark': params.get('remarks', ''),
                'employee_id': 6509,
                'mobile_app_booking': True,
                # Set time fields for the wizard
                'start_hour': str(date_start.hour + 8),
                'start_minute': str(date_start.minute - (date_start.minute % 15)),
                'end_hour': str(date_end.hour + 8),
                'end_minute': str(date_end.minute - (date_end.minute % 15))
            }

            wizard = request.env['wiz.edit.booking'].sudo().create(wizard_vals)

            wizard.create_booking()

            # Get the created booking
            booking = request.env['service.booking'].sudo().search([
                ('partner_id', '=', partner.id),
                ('datetime_start', '=', date_start),
                ('datetime_end', '=', date_end),
                ('therapist_id', '=', params['therapist_id'])
            ], order='create_date desc', limit=1)

            if not booking:
                return self._error_response("Failed to create booking", 500)

            message = (
                'Monthly booking limit reached. Booking has been added to waiting list.'
                if booking.state == 'waiting_list'
                else 'Wellness service booked successfully'
            )
            return {
                'success': True,
                'booking': {
                    'id': booking.id,
                    'service_name': booking.category_id.name,
                    'therapist_name': booking.therapist_id.name,
                    'start_datetime': booking.datetime_start.strftime('%Y-%m-%dT%H:%M:%S'),
                    'end_datetime': booking.datetime_end.strftime('%Y-%m-%dT%H:%M:%S'),
                    'state': booking.state,
                    'remarks': booking.remark
                },
                'message': message
            }
        except (ValidationError, UserError) as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error("Failed to book wellness service: %s", str(e))
            return self._error_response(f"Booking failed: {str(e)}", 500)

    @http.route('/amore/api/wellness-services/cancel', type='json', auth='none', methods=['POST'], csrf=False)
    def cancel_wellness_booking(self, **kw):
        err = self._check_api_key()
        if err: return err
        params = json.loads(request.httprequest.data)
        try:
            booking = request.env['service.booking'].sudo().browse(int(params.get('booking_id')))

            if booking.state not in ['pending', 'waiting_list', 'confirmed']:
                raise ValidationError('Booking cannot be cancelled, please contact the administrator for more details')

            if booking.state == 'confirmed':
                limit_hours = self._get_config_int('amore.wellness_confirmed_cancel_limit_hours', 24)
                booking_start = fields.Datetime.to_datetime(booking.datetime_start) if booking.datetime_start else False
                now = fields.Datetime.to_datetime(fields.Datetime.now())

                if not booking_start:
                    raise ValidationError('Booking cannot be cancelled, please contact the administrator for more details')

                if booking_start - now < timedelta(hours=limit_hours):
                    raise ValidationError(
                        f"Confirmed booking can only be cancelled at least {limit_hours} hours before the booking time."
                    )

            booking.sudo().write({'state':'cancelled'})
            return {"success": True, "message": "Booking cancelled successfully"}
        except Exception as e:
            _logger.warning(e)
            return self._error_response(f"Errors in cancelling wellness booking {e}", 400)

    # --- DECLARATION FORM ---
    def _mimetype_for_extension(self, ext):
        """Return mimetype for common file extensions (PDF, images)."""
        ext = (ext or '').lower().lstrip('.')
        mimetypes = {
            'pdf': 'application/pdf',
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'png': 'image/png',
            'gif': 'image/gif',
            'webp': 'image/webp',
        }
        return mimetypes.get(ext, 'application/octet-stream')

    @http.route('/amore/api/members/declaration-form', type='json', auth='none', methods=['POST'], csrf=False)
    def upload_member_declaration_form(self, **kw):
        """Upload member declaration form document.
        Stores the base64 as an ir.attachment linked to the partner and posts to chatter.
        Optional: attachment_filename (e.g. declaration.pdf) or file_extension (e.g. pdf, jpg, png).
        """
        err = self._check_api_key()

        if err:
            return err

        try:
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")

            membership_id = params.get('membership_id')
            declaration_form_base64 = params.get('declaration_form_base64')
            # Optional declaration remarks to store on partner
            declaration_remarks = params.get('declaration_remarks') or params.get('notes') or ''
            attachment_filename = params.get('attachment_filename') or ''
            file_extension = (params.get('file_extension') or '').strip().lstrip('.').lower()

            if not membership_id:
                return self._error_response("membership_id is required")
            if not declaration_form_base64:
                return self._error_response("declaration_form_base64 is required")

            # Find member
            partner = request.env['res.partner'].sudo().search([
                ('membership', '=', membership_id)
            ], limit=1)

            if not partner:
                return self._error_response("Member not found", 404)

            # Mark declaration form as signed and store remarks if field exists
            if not hasattr(partner, 'declaration_form_signed'):
                return self._error_response("Declaration form signing is not available", 500)

            write_vals = {'declaration_form_signed': True}
            if hasattr(partner, 'declaration_remarks') and declaration_remarks:
                write_vals['declaration_remarks'] = declaration_remarks
            partner.write(write_vals)

            # Build attachment name and mimetype (default PDF)
            if attachment_filename:
                name = attachment_filename
                ext = name.rsplit('.', 1)[-1] if '.' in name else ''
            else:
                ext = file_extension or 'pdf'
                membership_safe = (partner.membership or str(partner.id)).replace(' ', '_')
                today_str = fields.Date.to_string(fields.Date.today())
                name = 'declaration_form_%s_%s.%s' % (membership_safe, today_str, ext)
            mimetype = self._mimetype_for_extension(ext)

            attachment = request.env['ir.attachment'].sudo().create({
                'name': name,
                'type': 'binary',
                'datas': declaration_form_base64,
                'res_model': 'res.partner',
                'res_id': partner.id,
                'mimetype': mimetype,
            })

            # Post in chatter as Mobile Bot user to avoid public/anonymous user issues
            mobile_bot = request.env.ref('am_mobile_api.user_mobile_bot', raise_if_not_found=False)
            if mobile_bot:
                partner.with_user(mobile_bot).message_post(
                    body='Declaration form uploaded from mobile',
                    attachment_ids=[attachment.id],
                )

            return {
                "success": True,
                "message": "Declaration Form uploaded successfully",
                "attachment_id": attachment.id,
            }

        except ValueError as e:
            return self._error_response(f"Invalid input: {str(e)}")
        except Exception as e:
            _logger.error("Declaration form upload failed: %s", str(e), exc_info=True)
            return self._error_response("Declaration form upload failed", 500)
