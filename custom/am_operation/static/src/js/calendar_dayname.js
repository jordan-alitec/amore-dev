/** @odoo-module **/

import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { ServiceCalendarCommonRenderer } from "@am_operation/js/service_calendar_common_renderer";
import { patch } from "@web/core/utils/patch";

patch(CalendarCommonRenderer.prototype, "am_operation.CalendarCommonRenderer.dayName", {
    get options() {
        const options = this._super(...arguments);
        if (this.props.model.scale === "day") {
            options.titleFormat = {
                weekday: "long",
                year: "numeric",
                month: "long",
                day: "numeric",
            };
        }
        return options;
    },
});

patch(ServiceCalendarCommonRenderer.prototype, "am_operation.ServiceCalendarCommonRenderer.dayName", {
    get options() {
        const options = this._super(...arguments);
        if (this.props.model.scale === "day") {
            options.titleFormat = {
                weekday: "long",
                year: "numeric",
                month: "long",
                day: "numeric",
            };
        }
        return options;
    },
});