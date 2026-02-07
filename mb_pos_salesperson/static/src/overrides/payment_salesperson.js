/** @odoo-module */
import { patch } from "@web/core/utils/patch";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { PosOrder } from "@point_of_sale/app/models/pos_order";
import { SelectionPopup } from "@point_of_sale/app/utils/input_popups/selection_popup";
import { makeAwaitable } from "@point_of_sale/app/store/make_awaitable_dialog";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { useService } from "@web/core/utils/hooks";

// Patch the ControlButtons component and handle click from our XML-inserted button
patch(ControlButtons.prototype, {
    setup() {
        super.setup();
        this.orm = useService("orm");
    },
    async onClickSalesperson() {
        const cfgData = await this.orm.call("pos.config", "read", [[this.pos.config.id], ["pos_salesperson_id"]]);
        const cfg = Array.isArray(cfgData) && cfgData.length ? cfgData[0] : {};
        const extractIds = (m2m) => Array.isArray(m2m) ? m2m.map((r) => Array.isArray(r) ? r[0] : r) : [];
        const ids = extractIds(cfg.pos_salesperson_id || []);
        // Fixed: Use lowercase 'true' instead of 'True'
        const employees = ids.length ? await this.orm.call("hr.employee", "search_read", [[["id", "in", ids], ["is_sales_person", "=", true]], ["name"]]) : [];
        const list = employees.map((e) => ({ id: e.id, label: e.name, item: e }));
        
        if (!list.length) {
            await this.dialog.add(AlertDialog, { 
                title: "No Salespersons", 
                body: "No salespersons found. Please ensure employees have 'Is Salesperson' enabled." 
            });
            return;
        }
        
        const selected = await makeAwaitable(this.dialog, SelectionPopup, { title: "Select Salesperson", list });
        if (selected) {
            const order = this.pos.get_order();
            if (order) {
                // Store locally to avoid interfering with POS related-model indices
                order.salespersonLocalId = selected.id;
                order.salespersonLocalName = selected.name || selected.label;
            }
        }
    },
});

// Persist salesperson on orders
patch(PosOrder.prototype, {
    setup(vals) {
        super.setup(vals);
        this.salespersonLocalId = vals.salespersonLocalId || false;
        this.salespersonLocalName = vals.salespersonLocalName || "";
    },
    serialize() {
        const data = super.serialize(...arguments);
        data.salesperson_id = this.salespersonLocalId || false;
        return data;
    },
});

// Enforce salesperson selection before validating an order
patch(PaymentScreen.prototype, {
    async validateOrder(isForceValidate) {
        const order = this.currentOrder;
        if (!order.salespersonLocalId) {
            const orm = this.env.services.orm;
            const cfgData = await orm.call("pos.config", "read", [[this.pos.config.id], ["pos_salesperson_id"]]);
            const cfg = Array.isArray(cfgData) && cfgData.length ? cfgData[0] : {};
            const extractIds = (m2m) => Array.isArray(m2m) ? m2m.map((r) => Array.isArray(r) ? r[0] : r) : [];
            const ids = extractIds(cfg.pos_salesperson_id || []);
            // Fixed: Removed empty array and use lowercase 'true'
            const employees = ids.length ? await orm.call("hr.employee", "search_read", [[["id", "in", ids], ["is_sales_person", "=", true]], ["name"]]) : [];
            if (!employees.length) {
                await this.dialog.add(AlertDialog, { title: "Salesperson required", body: "No salespersons configured for this POS. Please set them in POS configuration and ensure 'Is Salesperson' is enabled." });
                return;
            }
            const list = employees.map((e) => ({ id: e.id, label: e.name, item: e }));
            const selected = await makeAwaitable(this.dialog, SelectionPopup, { title: "Select Salesperson", list });
            if (!selected) return;
            order.salespersonLocalId = selected.id;
            order.salespersonLocalName = selected.name || selected.label;
        }
        return await super.validateOrder(isForceValidate);
    },
});