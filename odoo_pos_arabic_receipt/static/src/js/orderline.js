/** @odoo-module */

// import { Orderline } from "@point_of_sale/app/generic_components/orderline/orderline";
// import { patch } from "@web/core/utils/patch";

// patch(Orderline.prototype, {
//     getDisplayData() {
//         return {
//             ...super.getDisplayData(),
//             productNameArabic: this.get_product().name_arabic,
//         };
//     },
// });



import { Orderline } from "@point_of_sale/app/generic_components/orderline/orderline";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import { patch } from "@web/core/utils/patch";

patch(PosOrderline.prototype, {

    setup() {
        super.setup(...arguments);
        this.name_arabic = this.name_arabic || "";
    },

    getDisplayData() {
        let data = this.get_product().raw.name_arabic
        if (data == false){
            data = ""
        }
        return {
           ...super.getDisplayData(),
           name_arabic : data,
        };
    },
});

patch(Orderline, {
    props: {
        ...Orderline.props,
        line: {
            ...Orderline.props.line,
            shape: {
                ...Orderline.props.line.shape,
                name_arabic: { type: String, optional: true  },
            },
        },
    },
});
