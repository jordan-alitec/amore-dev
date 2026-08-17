/** @odoo-module **/
import { useService } from "@web/core/utils/hooks";
import { CalendarCommonPopover } from "@web/views/calendar/calendar_common/calendar_common_popover";
import { AlertDialog } from "@am_operation/js/confirmation_dialog";

export class ServiceCalendarCommonPopover extends CalendarCommonPopover {
    setup() {
        super.setup();
        this.ormService = useService("orm");
        this.actionService = useService("action");
        this.dialog = useService("dialog");
    }

    async onConfirmEvent() {
        const resModel = this.props.model.resModel
        const resId = this.props.record.id
        await this.ormService.call(resModel,'button_confirm',[[resId]]);
        await this.props.model.load();
        this.props.close();
    }

    get canConfirm() {
        return ['waiting_list', 'new'].includes(this.props.record.rawRecord.state)
    }

    get isEventEditable() {
        return false;
    }

    async onEditAuthenticate() {
        const resModel = this.props.model.resModel;
        const resId = this.props.record.id;
        try {
            const action = await this.ormService.call(
                resModel,
                'action_authenticate_edit',
                [[resId]]
            );

            if (action) {
                await this.actionService.doAction(action, {
                    onClose: (closeInfo) => {
                        this.props.model.load();
                    },
                });
            }
        } catch (error) {
            console.error("Error calling action_authenticate_edit:", error);
        }
        this.props.close();
    }

    async onViewAuthenticate() {
        const resModel = this.props.model.resModel;
        const resId = this.props.record.id;
        const action = await this.ormService.call(
            resModel,
            'action_view_booking',
            [[resId]]
        );

        if (action) {
            await this.actionService.doAction(action, {
                onClose: (closeInfo) => {
                    this.props.model.load();
                },
            });
        }
        this.props.close();
    }
}

ServiceCalendarCommonPopover.components = {
    ...CalendarCommonPopover.components,
};
ServiceCalendarCommonPopover.subTemplates = {
    ...CalendarCommonPopover.subTemplates,
    footer: "calendar.ServiceCalendarCommonPopover.footer",
};
