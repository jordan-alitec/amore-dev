# -*- coding: utf-8 -*-

from odoo import models, fields, api
import json

class ApiRequestLog(models.Model):
    _name = 'api.request.log'
    _description = 'API Request Logging'
    _order = 'request_time desc'
    _rec_name = 'endpoint'

    api_key_id = fields.Many2one('api.key', 'API Key', required=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', 'User', related='api_key_id.user_id', store=True)
    endpoint = fields.Char('Endpoint', required=True)
    method = fields.Char('HTTP Method', required=True)
    request_time = fields.Datetime('Request Time', default=fields.Datetime.now)
    response_time_ms = fields.Float('Response Time (ms)')
    status_code = fields.Integer('Status Code')
    success = fields.Boolean('Success')
    error_message = fields.Text('Error Message')
    request_ip = fields.Char('Request IP')
    user_agent = fields.Text('User Agent')
    request_data = fields.Text('Request Data')
    response_size = fields.Integer('Response Size (bytes)')
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company)

    @api.model
    def log_request(self, api_key_id, endpoint, method, status_code, 
                   response_time_ms=0, success=True, error_message=None,
                   request_ip=None, user_agent=None, request_data=None, response_size=0):
        """Log an API request"""
        
        # Sanitize request data to avoid storing sensitive information
        sanitized_data = self._sanitize_request_data(request_data)
        
        return self.create({
            'api_key_id': api_key_id,
            'endpoint': endpoint,
            'method': method,
            'status_code': status_code,
            'response_time_ms': response_time_ms,
            'success': success,
            'error_message': error_message,
            'request_ip': request_ip,
            'user_agent': user_agent,
            'request_data': sanitized_data,
            'response_size': response_size,
        })

    def _sanitize_request_data(self, request_data):
        """Remove sensitive data from request logs"""
        if not request_data:
            return None
        
        try:
            data = json.loads(request_data) if isinstance(request_data, str) else request_data
            
            # Remove sensitive fields
            sensitive_fields = ['password', 'api_key', 'token', 'nric', 'passport']
            
            if isinstance(data, dict):
                sanitized = {}
                for key, value in data.items():
                    if key.lower() in sensitive_fields:
                        sanitized[key] = '***REDACTED***'
                    else:
                        sanitized[key] = value
                return json.dumps(sanitized)
            
            return json.dumps(data)
        except Exception:
            return str(request_data)[:500]  # Truncate if can't parse

    @api.model
    def get_api_usage_stats(self, api_key_id=None, days=30):
        """Get API usage statistics"""
        domain = []
        if api_key_id:
            domain.append(('api_key_id', '=', api_key_id))
        
        # Date filter
        from datetime import datetime, timedelta
        date_from = fields.Datetime.now() - timedelta(days=days)
        domain.append(('request_time', '>=', date_from))
        
        logs = self.search(domain)
        
        stats = {
            'total_requests': len(logs),
            'successful_requests': len(logs.filtered('success')),
            'failed_requests': len(logs.filtered(lambda x: not x.success)),
            'avg_response_time': sum(logs.mapped('response_time_ms')) / len(logs) if logs else 0,
            'endpoints': {},
            'daily_usage': {},
            'status_codes': {},
        }
        
        # Endpoint breakdown
        for log in logs:
            endpoint = log.endpoint
            if endpoint not in stats['endpoints']:
                stats['endpoints'][endpoint] = {'count': 0, 'success': 0, 'failed': 0}
            stats['endpoints'][endpoint]['count'] += 1
            if log.success:
                stats['endpoints'][endpoint]['success'] += 1
            else:
                stats['endpoints'][endpoint]['failed'] += 1
        
        # Daily usage
        for log in logs:
            day = log.request_time.date().strftime('%Y-%m-%d')
            if day not in stats['daily_usage']:
                stats['daily_usage'][day] = 0
            stats['daily_usage'][day] += 1
        
        # Status codes
        for log in logs:
            code = log.status_code or 0
            if code not in stats['status_codes']:
                stats['status_codes'][code] = 0
            stats['status_codes'][code] += 1
        
        return stats

    @api.model
    def cleanup_old_logs(self, days=90):
        """Clean up old log entries"""
        from datetime import datetime, timedelta
        
        cutoff_date = fields.Datetime.now() - timedelta(days=days)
        old_logs = self.search([('request_time', '<', cutoff_date)])
        count = len(old_logs)
        old_logs.unlink()
        
        return count 