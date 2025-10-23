/** @odoo-module */

import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import { patch } from "@web/core/utils/patch";
import { parseFloat as oParseFloat } from "@web/views/fields/parsers";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";

/* ----------------------------
   PATCH 1: set_discount cleanup
----------------------------- */
patch(PosOrderline.prototype, {
    set_discount(discount) {
        const order = this.order_id;

        // Parse numeric discount safely
        const parsed_discount =
            typeof discount === "number"
                ? discount
                : isNaN(parseFloat(discount))
                ? 0
                : parseFloat("" + discount);

        const disc = Math.min(Math.max(parsed_discount || 0, 0), 100);
        this.discount = disc;
        this.discountStr = "" + disc;
        this.setDirty();
        // No alerts here — validation moved to finalizeValidation()
    },
});

/* -------------------------------------
   PATCH 2: Validate price & discount at payment (multiple products)
-------------------------------------- */
patch(PaymentScreen.prototype, {
    async _finalizeValidation() {
        const order = this.currentOrder;
        const config = order?.config;
        if (!order || !order.get_orderlines().length) {
            await super._finalizeValidation();
            return;
        }

        let violatedLines = [];

        for (const line of order.get_orderlines()) {
            const product = line.get_product();
            if (!product) continue;

            const listPrice = product.lst_price || 0;
            const unitPrice = line.get_unit_price();
            const discountPercent = line.discount || 0;
            
            // Calculate final price after discount
            const finalPrice = unitPrice * (1 - discountPercent / 100);

            // PRODUCT-BASED LIMIT
            if (config.apply_discount_limit === "product" && product.product_discount_limit) {
                const discountLimit = product.product_discount_limit || 0;
                const minimumAllowedPrice = listPrice - discountLimit;
                
                if (finalPrice < minimumAllowedPrice) {
                    violatedLines.push({
                        name: product.display_name,
                        entered: finalPrice.toFixed(2),
                        minimum: minimumAllowedPrice.toFixed(2),
                        listPrice: listPrice.toFixed(2),
                    });
                }
            }

            // CATEGORY-BASED LIMIT
            else if (config.apply_discount_limit === "product_category") {
                const categ = product.pos_categ_id;
                if (categ && categ.discount_limit) {
                    const catMinPrice = listPrice - categ.discount_limit;
                    
                    if (finalPrice < catMinPrice) {
                        violatedLines.push({
                            name: product.display_name,
                            entered: finalPrice.toFixed(2),
                            minimum: catMinPrice.toFixed(2),
                            listPrice: listPrice.toFixed(2),
                        });
                    }
                }
            }

            // EMPLOYEE-BASED LIMIT
            else if (config.apply_discount_limit === "empl") {
                const user = order.user_id;
                if (user && user.pos_discount_limit !== undefined) {
                    if (discountPercent > user.pos_discount_limit) {
                        violatedLines.push({
                            name: product.display_name,
                            entered: discountPercent.toFixed(2) + "%",
                            minimum: user.pos_discount_limit.toFixed(2) + "%",
                            listPrice: null,
                        });
                    }
                }
            }
        }

        // Show alert if any violations exist
        if (violatedLines.length > 0) {
            const msg = violatedLines
                .map((p) => {
                    if (p.listPrice) {
                        return `• ${p.name}: Final price ${p.entered}, minimum allowed ${p.minimum} (List price: ${p.listPrice})`;
                    } else {
                        return `• ${p.name}: Discount ${p.entered}, maximum allowed ${p.minimum}`;
                    }
                })
                .join("\n");

            this.dialog.add(AlertDialog, {
                title: _t("Discount Limit Exceeded"),
                body: msg,
            });
            return; // Stop payment
        }

        // All good → proceed
        await super._finalizeValidation();
    },
});