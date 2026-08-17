/** @odoo-module **/

import { CalendarModel } from "@web/views/calendar/calendar_model";

export class ServiceCalendarModel extends CalendarModel {
    async loadResources(data) {
        if (this.meta.resModel === "service.booking" && this.fieldColumnExt === "therapist_id") {
            const employees = await this.orm.call("hr.employee", "get_therapist_list", []);
            const resources = employees.map((employee) => ({
                id: employee.id,
                title: employee.therapist_name_display,
            }));

            const visibleRecords = Object.values(data.records || {});
            const hasUnassignedBooking = visibleRecords.some((record) => {
                const value = record.rawRecord && record.rawRecord[this.fieldColumnExt];
                return !value || (Array.isArray(value) && !value[0]);
            });

            if (hasUnassignedBooking) {
                resources.push({
                    id: false,
                    title: "N/A",
                });
            }

            return Array.from(new Map(resources.map((item) => [item.id, item])).values());
        }

        if (super.loadResources) {
            return super.loadResources(data);
        }
        return [];
    }
}
