/** @odoo-module **/
import { ReceiptHeader } from "@point_of_sale/app/screens/receipt_screen/receipt/receipt_header/receipt_header";
import { patch } from "@web/core/utils/patch";
import { usePos } from "@point_of_sale/app/store/pos_hook";

patch(ReceiptHeader.prototype, {
    setup() {
        super.setup();
        this.pos = usePos();
    },
});
