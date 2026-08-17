/** @odoo-module **/

import { ListController } from "@web/views/list/list_controller";
import { registry } from "@web/core/registry";
import { listView } from "@web/views/list/list_view";

export class PartnerSimpleListController extends ListController {
    setup() {
        super.setup();
    }

    async openWizard() {
        await this.actionService.doAction("am_partner_ui.action_wiz_partner_create");
    }
}

export const partnerSimpleListView = {
    ...listView,
    Controller: PartnerSimpleListController,
    buttonTemplate: "am_partner_ui.PartnerSimpleListButtons",
};

registry.category("views").add("partner_simple_list", partnerSimpleListView);
