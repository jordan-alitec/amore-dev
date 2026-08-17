/** @odoo-module **/

import { CalendarRenderer } from '@web/views/calendar/calendar_renderer';
import { patch } from "@web/core/utils/patch";
import { TrainerCommonRenderer } from "./trainer_common_renderer";

export class TrainerCalendarRenderer extends CalendarRenderer {
    setup() {
        super.setup();
    }

    get options() {
        const options = super.options;

        options.dayMaxEvents = false;
        options.eventDidMount = this.eventDidMount.bind(this);
        options.editable = false;
        options.eventStartEditable = false;
        options.eventDurationEditable = false;
        options.eventResizableFromStart = false;
        options.selectable = false;
        options.selectMirror = false;
        options.eventAllow = () => false;

        if (this.props.model.resources) {
            options.resources = this.props.model.resources;
        }

        if (this.props.model.businessHourStart) {
            options.slotMinTime = `${this.props.model.businessHourStart}:00:00`;
        }
        if (this.props.model.businessHourEnd) {
            options.slotMaxTime = `${parseInt(this.props.model.businessHourEnd)}:00:00`;
        }

        options.slotDuration = '00:15:00';
        options.slotLabelInterval = '00:15:00';
        options.slotLabelFormat = {
            hour: "numeric",
            minute: '2-digit',
            hour12: true,
        };

        options.plugins = this.fetchPlugins();
        options.schedulerLicenseKey = 'GPL-My-Project-Is-Open-Source';

        return options;
    }

    fetchPlugins() {
        return ["dayGrid", "timeGrid", "luxon", "resourceTimeGrid"];
    }
}

TrainerCalendarRenderer.components = {
    ...CalendarRenderer.components,
    day: TrainerCommonRenderer,
    week: TrainerCommonRenderer,
    month: TrainerCommonRenderer,
};
