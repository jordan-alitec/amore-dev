/** @odoo-module **/

import { registry } from "@web/core/registry";
import { ListRenderer } from "@web/views/list/list_renderer";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";
import { TextField, ListTextField } from "@web/views/fields/text/text_field";
import { CharField } from "@web/views/fields/char/char_field";

const { Component, useEffect } = owl;

export class SectionAndNoteListRenderer extends ListRenderer {
    /**
     * The purpose of this extension is to allow sections and notes in the one2many list
     * primarily used on Sales Orders and Invoices
     *
     * @override
     */
    setup() {
        super.setup();
        this.titleField = "name";
        useEffect(
            () => this.focusToName(this.props.list.editedRecord),
            () => [this.props.list.editedRecord]
        )
    }

    focusToName(editRec) {
        if (editRec && editRec.isVirtual && this.isSectionOrNote(editRec)) {
            const col = this.state.columns.find((c) => c.name === this.titleField);
            this.focusCell(col, null);
        }
    }

    isSectionOrNote(record=null) {
        record = record || this.record;
        return ['line_section', 'line_note'].includes(record.data.display_type);
    }

    getRowClass(record) {
        const existingClasses = super.getRowClass(record);
        return `${existingClasses} o_is_${record.data.display_type}`;
    }

    getCellClass(column, record) {
        const classNames = super.getCellClass(column, record);
        if (column.type == "button_group"
        && column.buttons[0].clickParams.name != 'action_remove_order_discount' && column.buttons[0].clickParams.name != 'action_remove_category_discount'
        && this.isSectionOrNote(record) && column.widget !== "handle" && column.name !== this.titleField)
        {
            return `${classNames} o_hidden`;
        }
        if (column.type == "field" && this.isSectionOrNote(record) && column.widget !== "handle" && column.name !== this.titleField)
        {
            return `${classNames} o_hidden`;
        }
        return classNames;
    }

    getColumns(record) {
        const columns = super.getColumns(record);
        if (record.data.name === 'Order Discount' || record.data.name === 'Category Discount') {
            return this.getSectionColumns(columns, record.data.name);
        }
        if (this.isSectionOrNote(record)) {
            return this.getSectionColumns(columns, record.data.name);
        }
        return columns;
    }

    getSectionColumns(columns, recordName) {
        const isOrderDiscount = recordName === 'Order Discount';
        const isCategoryDiscount = recordName === 'Category Discount';

        const sectionCols = columns.filter((col) =>
            col.widget === "handle" ||
            (col.type === "field" && col.name === this.titleField) ||
            (col.type === "button_group" && (
                (isOrderDiscount && col.buttons[0].clickParams.name === 'action_remove_order_discount') ||
                (isCategoryDiscount && col.buttons[0].clickParams.name === 'action_remove_category_discount')
            ))
        );
        sectionCols.sort((a, b) => {
            if (a.widget === "handle") return -1;
            if (b.widget === "handle") return 1;
            if (a.name === this.titleField) return -1;
            if (b.name === this.titleField) return 1;
            return 0;
        });

        return sectionCols.map((col, index) => {
            if (col.name === this.titleField) {
                const colspan = columns.length - sectionCols.length + 1;
                return { ...col, colspan };
            } else {
                return { ...col };
            }
        });
    }
}
SectionAndNoteListRenderer.template = "account.sectionAndNoteListRenderer";

export class SectionAndNoteFieldOne2Many extends X2ManyField {}
SectionAndNoteFieldOne2Many.additionalClasses = ['o_field_one2many'];
SectionAndNoteFieldOne2Many.components = {
    ...X2ManyField.components,
    ListRenderer: SectionAndNoteListRenderer,
};

export class SectionAndNoteText extends Component {
    get componentToUse() {
        return this.props.record.data.display_type === 'line_section' ? CharField : TextField;
    }
}
SectionAndNoteText.template = "account.SectionAndNoteText";
SectionAndNoteText.additionalClasses = ["o_field_text"];

export class ListSectionAndNoteText extends SectionAndNoteText {
    get componentToUse() {
        return this.props.record.data.display_type !== "line_section"
            ? ListTextField
            : super.componentToUse;
    }
}

registry.category("fields").add("section_and_note_one2many_custom", SectionAndNoteFieldOne2Many);
registry.category("fields").add("section_and_note_text_custom", SectionAndNoteText);
registry.category("fields").add("list.section_and_note_text_custom", ListSectionAndNoteText);
