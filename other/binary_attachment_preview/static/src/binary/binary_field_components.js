/** @odoo-module */

import { registry } from "@web/core/registry";
import { BinaryField } from "@web/views/fields/binary/binary_field";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

const { useState, onWillStart, onWillRender } = owl;

export class BinaryFieldPreview extends BinaryField {

    setup() {
        super.setup(...arguments);
        this.messaging = useService("messaging");
        this.rpc = useService("rpc");
        this.state = useState({
            data_file: undefined,
            attachment: undefined,
            isPreview: false,
        });
        onWillStart(async () => {
            this.getAttachmentInfo();
        });
        onWillRender(async () => {
            this.getAttachmentInfo();
        });
    }

    async getAttachmentInfo() {
        try {
            var data_file = await this.rpc("/get/attachment/details", {
                'res_id': this.props.record.resId,
                'model': this.props.record.resModel,
                'size': this.props.record.data[this.props.name],
                'res_field': this.props.name || this.props.fileNameField,
            });
            if (data_file
                && ((this.state.data_file && (
                    this.state.data_file.id != data_file.id || this.state.data_file.type != data_file.type
                )) || !this.state.data_file)) {
                this.messaging.get().then((messaging) => {
                    var attachment = messaging.models["Attachment"].insert({
                        id: data_file.id,
                        filename: data_file.name,
                        name: data_file.name,
                        mimetype: data_file.type,
                    });
                    this.state.attachment = attachment;
                    this.state.isPreview = attachment.isViewable;
                });
                this.state.data_file = data_file;
            }
        } catch (e) {
            this.state.data_file = undefined;
            this.state.attachment = undefined;
            this.state.isPreview = false;
        }
    }

    get isPreviewAttachment() {
        return this.state.attachment && this.state.attachment.isViewable;
    }

    async previewAttachment() {
        if (this.state.attachment && this.state.attachment.isViewable) {
            this.messaging.get().then((messaging) => {
                const attachmentList = messaging.models["AttachmentList"].insert({
                    selectedAttachment: this.state.attachment,
                });
                this.dialog = messaging.models["Dialog"].insert({
                    attachmentListOwnerAsAttachmentView: attachmentList,
                });
            });
        }
        return;
    }

}

BinaryFieldPreview.template = "binary_attachment_preview.BinaryFieldPreview";

registry.category("fields").add("binary_preview", BinaryFieldPreview);
