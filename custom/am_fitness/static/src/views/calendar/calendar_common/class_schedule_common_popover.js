/** @odoo-module **/
import { useService } from "@web/core/utils/hooks";
import { CalendarCommonPopover } from "@web/views/calendar/calendar_common/calendar_common_popover";

export class ClassScheduleCommonPopover extends CalendarCommonPopover {
    setup() {
        super.setup();
        this.actionService = useService("action");
    }

    async onViewBookings(ev) {
        ev.preventDefault();
        const scheduleId = this.props.record.id;
        await this.actionService.doAction({
            type: 'ir.actions.act_window',
            name: this.props.record.title,
            res_model: 'class.booking',
            views: [[false, 'kanban'], [false, 'tree'], [false, 'form']],
            target: 'current',
            domain: [['class_schedule_id', '=', scheduleId], ['state','not in', ['cancelled']]],
            context: {
                default_class_schedule_id: scheduleId,
                search_default_group_by_check_in_status: 1,
            },
        });

        this.props.close();
    }

      async onEditBookings(ev) {
        ev.preventDefault();
        const scheduleId = this.props.record.id;

        await this.actionService.doAction({
            type: 'ir.actions.act_window',
            name: this.props.record.title,
            res_model: 'class.schedule',
            res_id: scheduleId,
            views: [[false, 'form']],
            target: 'current',
            context: {
                default_class_schedule_id: scheduleId,
            },
        });

        this.props.close();
    }
}

ClassScheduleCommonPopover.components = {
    ...CalendarCommonPopover.components,
};
ClassScheduleCommonPopover.subTemplates = {
    ...CalendarCommonPopover.subTemplates,
    footer: "class_schedule.ClassScheduleCommonPopover.footer",
};