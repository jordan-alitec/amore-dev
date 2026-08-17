/** @odoo-module **/

import { CalendarController } from "@web/views/calendar/calendar_controller";
import { useService } from "@web/core/utils/hooks";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { ConfirmationDialog, AlertDialog } from "@am_operation/js/confirmation_dialog";

export class CustomCalendarController extends CalendarController {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.state.showNormal = true;
        this.state.showWaitingList = false;
        this.state.showCancelled = false;
        this.state.showSidebar = true;
    }

    toggleSidebar() {
        this.state.showSidebar = !this.state.showSidebar;
        this._updateSidebarVisibility();
        this._notifyCalendarResize();
    }

    _updateSidebarVisibility() {
        const sidebarContainer = document.querySelector('.o_calendar_sidebar_container');
        if (sidebarContainer) {
            if (this.state.showSidebar) {
                sidebarContainer.classList.remove('sidebar-hidden');
            } else {
                sidebarContainer.classList.add('sidebar-hidden');
            }
        }
    }

    _notifyCalendarResize() {
        const dispatchResize = () => window.dispatchEvent(new Event('resize'));
        const dispatchRosterRefresh = () => {
            window.dispatchEvent(new CustomEvent('am_operation:calendar_sidebar_toggled'));
        };
        dispatchResize();
        dispatchRosterRefresh();
        requestAnimationFrame(() => {
            dispatchResize();
            dispatchRosterRefresh();
        });
        setTimeout(() => {
            dispatchResize();
            dispatchRosterRefresh();
        }, 300);
        setTimeout(() => {
            dispatchResize();
            dispatchRosterRefresh();
        }, 700);
    }

    async createRecord(record) {
        try {
            const confirmed = await this.confirmEvent(record);
            if (confirmed) {
                return this.model.load();
            }
        } catch (error) {
            this.showErrorMessage(error);
        }
        return false;
    }

    async confirmEvent(event) {
        try {
            const eventData = {
                start: {
                    ts: event.start && event.start.ts ? event.start.ts : null,
                    _zone: event.start && event.start._zone ? event.start._zone.name : null,
                },
                end: {
                    ts: event.end && event.end.ts ? event.end.ts : null,
                    _zone: event.end && event.end._zone ? event.end._zone.name : null,
                },
                isAllDay: event.isAllDay,
                therapist_id: event.therapist_id,
            };
            const action = await this.orm.call(
                'service.booking',
                'show_confirmation_wizard',
                [],
                { vals: eventData }
            );

            if (!action || typeof action !== 'object') {
                throw new Error('Invalid action received from server');
            }

            return new Promise((resolve) => {
                this.action.doAction(action, {
                    onClose: async (result) => {
                        if (result && result.special === 'confirm') {
                            if (result.type === 'ir.actions.act_window' && result.res_model === 'service.booking') {
                                await this.action.doAction(result, {
                                    onClose: async () => {
                                        await this.model.load();
                                        resolve(true);
                                    }
                                });
                            } else {
                                await this.model.load();
                                resolve(true);
                            }
                        } else if (result && result.special === 'cancel' || result && result.special == true) {
                            resolve(false);
                        } else {
                            await this.model.load();
                            resolve(true);
                        }
                    },
                });
            });
        } catch (error) {
            return false;
        }
    }

    async toggleFilter(filterType) {
        switch(filterType) {
            case 'normal':
                this.state.showNormal = !this.state.showNormal;
                break;
            case 'waiting':
                this.state.showWaitingList = !this.state.showWaitingList;
                break;
            case 'cancelled':
                this.state.showCancelled = !this.state.showCancelled;
                break;
        }
        await this.loadFilteredData();
    }

    async loadFilteredData() {
        try {
            const normalStates = ['pending', 'confirmed', 'absent', 'checked_in', 'checked_out'];
            let stateDomain = [];
            if (!this.state.showNormal && !this.state.showWaitingList && !this.state.showCancelled) {
                stateDomain = [['id', '=', false]];
            } else {
                let states = [];
                if (this.state.showNormal) {
                    states.push(...normalStates);
                }
                if (this.state.showWaitingList) {
                    states.push('waiting_list');
                }
                if (this.state.showCancelled) {
                    states.push('cancelled');
                }
                if (states.length > 0) {
                    stateDomain = [['state', 'in', states]];
                }
            }
            let baseDomain = Array.isArray(this.model.domain) ? this.model.domain : [];
            let finalDomain = [...baseDomain];
            if (stateDomain.length > 0) {
                finalDomain = [...finalDomain, ...stateDomain];
            }
            await this.model.load({
                domain: finalDomain,
            });
        } catch (error) {
            console.error('Error:', error);
        }
    }
}
