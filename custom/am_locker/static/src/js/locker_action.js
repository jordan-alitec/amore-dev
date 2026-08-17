/** @odoo-module **/

import { Component } from "@odoo/owl";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { onWillStart, onWillUpdateProps, onWillDestroy } from "@odoo/owl";

export class LockerGridField extends Component {
    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
    }

    async reloadView() {
        try {
            console.log('Attempting to reload view...');
            // Force reload of the current record
            if (this.props.record) {
                console.log('Reloading record...');
                await this.props.record.load();
                console.log('Record reloaded successfully');

                // Trigger update through props if available
                if (this.props.update) {
                    this.props.update();
                }
            }
        } catch (error) {
            console.log('View reload error:', error);
        }
    }

    get rows() {
        return this.props.record.data.rows || 1;
    }

    get columns() {
        return this.props.record.data.columns || 1;
    }

    get lockers() {
        return this.props.record.data.locker_ids?.records || [];
    }

    getLockerAt(row, col) {
        return this.lockers.find(locker =>
            locker.data.row === row && locker.data.column === col
        );
    }

    async openLockerFullView(lockerId) {
        console.log('Opening locker full view for:', lockerId);
        await this.action.doAction({
            type: 'ir.actions.act_window',
            res_model: 'branch.locker',
            res_id: lockerId,
            view_mode: 'form',
            views: [[false, 'form']],
            target: 'current',
            context: {
                create: false,
                delete: false,
            },
        });
    }

    async openLockerPopup(lockerId) {
        try {
            const action = await this.orm.call('branch.locker', 'action_open_update_wizard', [[lockerId]]);
            await this.action.doAction(action);
            await this.reloadView();
        } catch (error) {
            console.error('Error with wizard action:', error);
        }
    }

    range(start, end) {
        const result = [];
        for (let i = start; i <= end; i++) {
            result.push(i);
        }
        return result;
    }

    formatDate(dateString) {
        if (!dateString) return '';
        const date = new Date(dateString);
        const day = String(date.getDate()).padStart(2, '0');
        const month = String(date.getMonth() + 1).padStart(2, '0');
        const year = date.getFullYear();
        return `${day}-${month}-${year}`;
    }
}

LockerGridField.template = "am_locker.LockerGridTemplate";
LockerGridField.props = {
    ...standardFieldProps,
};

registry.category("fields").add("locker_grid", LockerGridField);

// Global function for backward compatibility
window.openLockerPopup = function(lockerId) {
    const action = {
        type: 'ir.actions.act_window',
        res_model: 'wiz.update.member.locker',
        view_mode: 'form',
        views: [[false, 'form']],
        target: 'new',
        context: {
            default_locker_id: lockerId
        }
    };

    try {
        // Try different ways to access the action service
        if (window.odoo && window.odoo.__DEBUG__ && window.odoo.__DEBUG__.services) {
            window.odoo.__DEBUG__.services.action.doAction(action);
        } else if (window.parent && window.parent.odoo && window.parent.odoo.__DEBUG__ && window.parent.odoo.__DEBUG__.services) {
            window.parent.odoo.__DEBUG__.services.action.doAction(action);
        } else if (odoo && odoo.services && odoo.services.action) {
            odoo.services.action.doAction(action);
        } else if (window.parent && window.parent.odoo && window.parent.odoo.services) {
            window.parent.odoo.services.action.doAction(action);
        } else {
            // Fallback: try to trigger action via RPC
            console.log('Attempting to open locker wizard for ID:', lockerId);
            // Use jQuery AJAX if available
            if (window.$ && window.$.ajax) {
                window.$.ajax({
                    url: '/web/action/load',
                    type: 'POST',
                    data: JSON.stringify({
                        jsonrpc: '2.0',
                        method: 'call',
                        params: {
                            action_id: action,
                            additional_context: {}
                        }
                    }),
                    contentType: 'application/json',
                    success: function(result) {
                        console.log('Action triggered successfully', result);
                    }
                });
            } else {
                alert(`Locker ID: ${lockerId} - Please use the wizard to update locker assignment.`);
            }
        }
    } catch (error) {
        console.error('Error opening locker wizard:', error);
        alert(`Locker ID: ${lockerId} - Please use the wizard to update locker assignment.`);
    }
};