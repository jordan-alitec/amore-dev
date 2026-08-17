/** @odoo-module **/

import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class PartnerKanbanController extends KanbanController {
    setup() {
        super.setup();
        this.actionService = useService("action");
    }

    async onNewPartnerClick() {
        await this.actionService.doAction("am_partner_ui.action_wiz_partner_create");
    }
}

export const partnerKanbanView = {
    ...kanbanView,
    Controller: PartnerKanbanController,
    buttonTemplate: "am_partner_ui.PartnerKanbanView.Buttons",
};

registry.category("views").add("partner_kanban_new", partnerKanbanView);
