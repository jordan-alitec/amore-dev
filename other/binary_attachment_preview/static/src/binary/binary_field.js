/** @odoo-module */
import basicFields from 'web.basic_fields';
import fieldRegistry from 'web.field_registry';

const FieldBinaryFilePreview = basicFields.FieldBinaryFile.extend({
    template: "binary_attachment_preview.BinaryFieldPreview",
});

fieldRegistry.add('binary_preview', FieldBinaryFilePreview);
