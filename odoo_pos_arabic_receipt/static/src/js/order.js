/** @odoo-module */

import { PosOrder } from "@point_of_sale/app/models/pos_order";
import { patch } from "@web/core/utils/patch";
import { sprintf } from "@web/core/utils/strings";

patch(PosOrder.prototype, {

    export_for_printing(baseUrl, headerData) {
        const result = super.export_for_printing(...arguments);
        if (this.get_partner()) {
            result.partner = this.config.enable_barcode_receipt && this.get_partner();
        }
        result.pos_bar_code = this.get_pos_bar_code();
        return result;
    },
    get_pos_bar_code(){
        return sprintf("/report/barcode/?barcode_type=Code128&value=%s&width=256&height=100&humanreadable=1", this.name);
    }
});