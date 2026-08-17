/** @odoo-module **/

import { CalendarController } from '@web/views/calendar/calendar_controller';
import { registry } from '@web/core/registry';
import { calendarView } from '@web/views/calendar/calendar_view';
import { TrainerCalendarModel } from './trainer_calendar_model';
import { TrainerCalendarRenderer } from './trainer_calendar_renderer';
import { patch } from "@web/core/utils/patch";
import { trainerViewHook } from "@am_personal_trainer/js/hooks";
import { serializeDateTime } from "@web/core/l10n/dates";
import { useService } from "@web/core/utils/hooks";

export class TrainerCalendarController extends CalendarController {
    setup() {
        super.setup();
        this.actionService = useService("action");
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        const functions = trainerViewHook({
            getDomain: () => this.model.computeDomain(this.model.data),
            getViewContext: () => (Object.assign({}, this.props.context, {
                scale: this.model.scale,
                focus_date: serializeDateTime(this.model.meta.date),
                start_date: serializeDateTime(this.model.rangeStart),
                stop_date: serializeDateTime(this.model.rangeEnd),
            })),
            getScale: () => this.model.scale,
            getFocusDate: () => this.model.meta.date,
        });
        Object.assign(this, functions);
    }

    async createRecord(record) {
        try {
            const confirmed = await this.authenticateAndCreate(record);
            if (confirmed) {
                return this.model.load();
            }
        } catch (error) {
            console.error('Failed to authenticate and create booking:', error);
        }
        return false;
    }

    async authenticateAndCreate(event) {
        try {
            // Extract event data similar to am_operation pattern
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
                trainer_id: event.trainer_id || (event.resource && event.resource.id) || null,
            };

            const action = await this.orm.call(
                'trainer.booking',
                'action_open_booking_authentication_wizard',
                [],
                { vals: eventData }
            );

            if (!action || typeof action !== 'object') {
                throw new Error('Invalid action received from server');
            }

            return new Promise((resolve) => {
                this.actionService.doAction(action, {
                    onClose: async (result) => {
                        // If wizard returns an action to open booking form, execute it
                        if (result && result.type === 'ir.actions.act_window' && result.res_model === 'trainer.booking') {
                            // Open the booking form with default values
                            await this.actionService.doAction(result, {
                                onClose: async (formResult) => {
                                    // After booking form is closed (saved or cancelled), reload calendar
                                    await this.model.load();
                                    resolve(true);
                                }
                            });
                        } else if (result && result.special === 'cancel') {
                            // User cancelled authentication
                            resolve(false);
                        } else {
                            // Default: reload calendar
                            await this.model.load();
                            resolve(true);
                        }
                    },
                });
            });
        } catch (error) {
            console.error('Authentication error:', error);
            return false;
        }
    }
}

export const trainerCalendarView = {
    ...calendarView,
    Controller: TrainerCalendarController,
    Model: TrainerCalendarModel,
    Renderer: TrainerCalendarRenderer,
};

registry.category("views").add("trainer_calendar", trainerCalendarView);