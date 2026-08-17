/** @odoo-module **/

import { Dialog } from "@web/core/dialog/dialog";
import { Component } from "@odoo/owl";

export class ConfirmationDialog extends Component {}
ConfirmationDialog.template = "am_operation.ConfirmationDialog";
ConfirmationDialog.components = { Dialog };

export class AlertDialog extends Component {}
AlertDialog.template = "am_operation.AlertDialog";
AlertDialog.components = { Dialog };