/** @odoo-module **/

import { useService } from "@web/core/utils/hooks";

const { useComponent, useEnv } = owl;

export function trainerViewHook({ getDomain, getViewContext }) {
    const component = useComponent();
    const env = useEnv();
    const actionService = useService("action");
    const orm = useService("orm");
    const notification = useService("notification");

    return {
        onClickPlanOrders: async () => {
            try {
                // Call the server method
                const result = await orm.call(
                    component.model.resModel,
                    "action_plan_trainer_booking",
                    [getDomain()],
                    {
                        context: getViewContext(),
                    }
                );

                // Run the returned action (open wizard)
                if (result && result.type === "ir.actions.act_window") {
//                    await component.actionService.doAction(result);

                    actionService.doAction({
                        type: "ir.actions.act_window",
                        name: 'Trainer Time Slot',
                        res_model: "wiz.edit.timeslot",
                        context:result.context,
                        views: [
                            [false, "form"],
                        ],
                        target: "new",
//                        domain: contractDomain,
                    });
                } else {
                    notification.add("No action returned.", { type: "warning" });
                }

                // Optionally reload the model
                await component.model.load();

            } catch (error) {
                console.error("Failed to plan trainer booking: "+ error);
                notification.add("Failed to plan trainer booking.", { type: "danger" });
            }
        },
    };
}
