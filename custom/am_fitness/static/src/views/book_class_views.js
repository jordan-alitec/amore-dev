/** @odoo-module **/

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { useBookClassButton } from "@am_fitness/views/book_class_hook";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";

export class ClassBookingListController extends ListController {
    setup() {
        super.setup();
        useBookClassButton();
    }
}

export class ClassBookingKanbanController extends KanbanController {
    setup() {
        super.setup();
        useBookClassButton();
    }
}

registry.category("views").add("class_booking_tree", {
    ...listView,
    Controller: ClassBookingListController,
    buttonTemplate: "ClassBookingListView.buttons",
});

registry.category("views").add("class_booking_kanban", {
    ...kanbanView,
    Controller: ClassBookingKanbanController,
    buttonTemplate: "ClassBookingKanbanView.buttons",
});

