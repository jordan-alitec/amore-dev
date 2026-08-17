/** @odoo-module **/

import { useService } from "@web/core/utils/hooks";
import { CalendarCommonPopover } from "@web/views/calendar/calendar_common/calendar_common_popover";

export class TrainerCommonPopover extends CalendarCommonPopover {
    setup() {
        super.setup();
        this.actionService = useService("action");
        this.orm = useService("orm");
        this.notification = useService("notification");
    }

    get isEventEditable() {
        return false;
    }

    async onCompleteSession(ev) {
        ev.preventDefault();
        const bookingId = this.props.record.id;
        const action = await this.orm.call(
            "trainer.booking",
            "action_open_attendance_wizard",
            [bookingId],
            {}
        );
        if (action) {
            await this.actionService.doAction(action);
        }
        this.props.close();
    }

    async onEditAuthenticate(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        const resModel = this.props.model.resModel;
        const resId = this.props.record.id;

        try {
            const action = await this.orm.call(
                resModel,
                'action_authenticate_edit',
                [[resId]]
            );

            if (action) {
                await this.actionService.doAction(action, {
                    onClose: () => {
                        this.props.model.load();
                    },
                });
            }
        } catch (error) {
            console.error("Error calling action_authenticate_edit:", error);
            this.notification.add(
                error?.message || "Unable to open the trainer booking update flow.",
                { type: "danger" }
            );
        }
        this.props.close();
    }

    async onViewStatus(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        const resModel = this.props.model.resModel;
        const resId = this.props.record.id;

        try {
            const action = await this.orm.call(
                resModel,
                "action_view_booking",
                [[resId]]
            );

            if (action) {
                await this.actionService.doAction(action, {
                    onClose: () => {
                        this.props.model.load();
                    },
                });
            }
        } catch (error) {
            console.error("Error calling action_view_booking:", error);
            this.notification.add(
                error?.message || "Unable to open the trainer booking status popup.",
                { type: "danger" }
            );
        }
        this.props.close();
    }
}

TrainerCommonPopover.template = "web.CalendarCommonPopover";
TrainerCommonPopover.subTemplates = {
    ...CalendarCommonPopover.subTemplates,
    footer: "trainer_booking.TrainerCommonPopover.footer",
};
