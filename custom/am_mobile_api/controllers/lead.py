# -*- coding: utf-8 -*-

import json
import logging
from datetime import datetime

from odoo import http, fields
from odoo.http import request
from odoo.exceptions import ValidationError, UserError, AccessError
from .general import AmoreApiController

_logger = logging.getLogger(__name__)


class AmoreLeadApiController(AmoreApiController):
    """
    Lead API Controller for Amore Mobile API
    Implements lead-related endpoints for creating and managing leads
    """
    # ============================================================================
    # LEAD ENDPOINTS
    # ============================================================================

    @http.route('/amore/api/leads/create', type='json', auth='none', methods=['POST'], csrf=False)
    def create_lead(self, **post):
        """
        Create a new lead through API.
        
        Required fields:
        - name: Lead/Opportunity name (required)
        
        Optional fields:
        - partner_name: Contact name
        - email_from: Email address
        - phone: Phone number
        - mobile: Mobile number
        - description: Description/Notes
        - type: 'lead' or 'opportunity' (default: 'lead')
        - team_id: Sales team ID
        - user_id: Salesperson ID
        - company_id: Company/Branch ID
        - source_id: Lead source ID
        - branch_code: Branch code (alternative to company_id)
        - date_deadline: Expected closing date (YYYY-MM-DD format)
        - tag_ids: List of tag names (strings) (e.g., ["Fitness", "Premium", "New Customer"])
        
        Example request:
        {
            "name": "New Lead",
            "partner_name": "John Doe",
            "email_from": "john@example.com",
            "phone": "12345678",
            "mobile": "87654321",
            "description": "Interested in fitness packages",
            "type": "lead",
            "branch_code": "CENTRAL",
            "tag_ids": ["Fitness", "Premium", "New Customer"]
        }
        """
        try:
            err = self._check_api_key()
            if err: return err
        
            # Get body parameters
            params = json.loads(request.httprequest.data)
            if not params:
                return self._error_response("No data provided in request body")
            
            # Validate required fields
            name = params.get('name')
            if not name:
                return self._error_response("name is required")
            
            # Prepare lead values
            lead_vals = {
                'name': name,
                'partner_name': params.get('partner_name', ''),
                'email_from': params.get('email_from', ''),
                'phone': params.get('phone', ''),
                'mobile': params.get('mobile', ''),
                'description': params.get('description', ''),
                'type': params.get('type', 'lead'),
            }
            
            # Validate type
            if lead_vals['type'] not in ['lead', 'opportunity']:
                return self._error_response("type must be 'lead' or 'opportunity'")
            
            # Handle branch/company
            company_id = None
            if params.get('company_id'):
                try:
                    company_id = int(params['company_id'])
                    company = request.env['res.company'].sudo().browse(company_id)
                    if not company.exists():
                        return self._error_response(f"Company with ID {company_id} not found", 404)
                except (ValueError, TypeError):
                    return self._error_response("Invalid company_id")
            elif params.get('branch_code'):
                # Find company by branch code
                company = request.env['res.company'].sudo().search([
                    ('company_registry', '=', params.get('branch_code'))
                ], limit=1)
                if company:
                    company_id = company.id
                else:
                    return self._error_response(f"Branch code '{params.get('branch_code')}' not found", 404)
            
            if company_id:
                lead_vals['company_id'] = company_id
            
            # Handle sales team
            if params.get('team_id'):
                try:
                    team_id = int(params['team_id'])
                    team = request.env['crm.team'].sudo().browse(team_id)
                    if not team.exists():
                        return self._error_response(f"Sales team with ID {team_id} not found", 404)
                    lead_vals['team_id'] = team_id
                except (ValueError, TypeError):
                    return self._error_response("Invalid team_id")
            
            # Handle salesperson
            if params.get('user_id'):
                try:
                    user_id = int(params['user_id'])
                    user = request.env['res.users'].sudo().browse(user_id)
                    if not user.exists():
                        return self._error_response(f"User with ID {user_id} not found", 404)
                    lead_vals['user_id'] = user_id
                except (ValueError, TypeError):
                    return self._error_response("Invalid user_id")
            
            # Handle lead source
            if params.get('source_id'):
                try:
                    source_id = int(params['source_id'])
                    source = request.env['utm.source'].sudo().browse(source_id)
                    if not source.exists():
                        return self._error_response(f"Source with ID {source_id} not found", 404)
                    lead_vals['source_id'] = source_id
                except (ValueError, TypeError):
                    return self._error_response("Invalid source_id")
            
            # Handle date deadline
            if params.get('date_deadline'):
                try:
                    date_deadline = datetime.strptime(params['date_deadline'], '%Y-%m-%d').date()
                    lead_vals['date_deadline'] = date_deadline
                except ValueError:
                    return self._error_response("Invalid date_deadline format. Use YYYY-MM-DD")
            
            # Handle tags - search by name and get IDs
            if params.get('tag_ids'):
                try:
                    if not isinstance(params['tag_ids'], list):
                        return self._error_response("tag_ids must be a list of tag names")
                    
                    tag_names = [str(tag_name).strip() for tag_name in params['tag_ids'] if tag_name]
                    if not tag_names:
                        return self._error_response("tag_ids list cannot be empty")
                    
                    # Search for tags by name
                    found_tag_ids = []
                    not_found_tags = []
                    
                    for tag_name in tag_names:
                        tag = request.env['crm.tag'].sudo().search([
                            ('name', '=', tag_name)
                        ], limit=1)
                        
                        if tag:
                            found_tag_ids.append(tag.id)
                        else:
                            not_found_tags.append(tag_name)
                    
                    # Report any tags that weren't found
                    if not_found_tags:
                        return self._error_response(
                            f"Tags not found: {', '.join(not_found_tags)}", 
                            404
                        )
                    
                    # Set tags using Many2many format: [(6, 0, [ids])]
                    if found_tag_ids:
                        lead_vals['tag_ids'] = [(6, 0, found_tag_ids)]
                        
                except Exception as e:
                    return self._error_response(f"Invalid tag_ids format: {str(e)}")
            
            # Create lead using Mobile Bot user
            mobile_bot = request.env.ref('am_mobile_api.user_mobile_bot')
            if not mobile_bot:
                return self._error_response("Mobile Bot user not found", 500)
            
            lead = request.env['crm.lead'].sudo().with_user(mobile_bot).create(lead_vals)
            # Reset the saleperson field
            lead.user_id = False
            return {
                'success': True,
                # 'lead': self._format_lead(lead),
                'message': 'Lead created successfully'
            }
            
        except ValidationError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Failed to create lead: {str(e)}", exc_info=True)
            return self._error_response(f"Failed to create lead: {str(e)}", 500)

