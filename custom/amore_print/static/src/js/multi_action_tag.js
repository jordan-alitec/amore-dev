odoo.define('amore_print.multi_action_tag', function (require) {
"use strict";

var AbstractAction = require('web.AbstractAction');
var core = require('web.core');

/* Created a new action tag to do multi action to open invoice and receipt */
var OpenInvoiceAndReceipt = AbstractAction.extend({
	//initializing template
    init: function (parent, params) {
    	var self = this;
        this._super.apply(this, arguments);
        this._multiActionCheck(params);
    },
	//start method
    start: function () {
        var self = this;
        var args = arguments;
        return this._super.apply(this, arguments);
    },

   //Open invoice and receipt once, pay action trigger
   async _multiActionCheck(params){
		var self = this
		if (params.context.report_url && params.context.invoice_action) {
            const reportUrl = params.context.report_url;
			const invoiceId = params.context.invoice_id;
			// Open invoice form
            self.do_action(params.context.invoice_action);
            // Open the PDF report in a new tab
            if (reportUrl) {
                window.open(reportUrl);
            }
		}
	}

});


core.action_registry.add('open_invoice_and_receipt', OpenInvoiceAndReceipt);

return {OpenInvoiceAndReceipt};

});
