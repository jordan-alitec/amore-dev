/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, useState } from "@odoo/owl";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class PosPanelWidget extends Component {
    setup() {
        // New record: always start on 'products'.
        // Existing record: read stored value — no write on mount, so no dirty form on open.
        const section = this.props.record.isNew
            ? 'products'
            : (this.props.record.data[this.props.name] || 'products');
        this.state = useState({ currentSection: section });
    }

    get currentSection() {
        return this.state.currentSection;
    }

    get options() {
        const hasLocker = Boolean(this.props.record.data.locker_branch_id);
        return [
            { value: 'products', label: 'PACKAGE / PRODUCT', visible: true },
            { value: 'conversion', label: 'CONVERSION', visible: true },
            { value: 'payment', label: 'PAYMENT OPTIONS', visible: true },
            { value: 'locker', label: 'LOCKER', visible: hasLocker },
        ];
    }

    async onSelect(value) {
        this.state.currentSection = value;
        await this.props.update(value);
    }
}

PosPanelWidget.template = "am_sale_ui.PosPanelWidget";
PosPanelWidget.props = {
    ...standardFieldProps,
};

registry.category("fields").add("pos_panel_widget", PosPanelWidget);
