/** @odoo-module **/

import { useService } from "@web/core/utils/hooks";

const { onWillStart, useComponent } = owl;

export function useBookClassButton() {
    const component = useComponent();
    const action = useService("action");

    component.onClickBookClass = () => {
        action.doAction({
            name: "Book Class",
            type: "ir.actions.act_window",
            res_model: "wiz.book.class",
            target: "new",
            views: [[false, "form"]],
            context: { is_modal: true },
        });
    };
}

