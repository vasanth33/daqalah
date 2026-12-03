# -*- coding: utf-8 -*-
from odoo import models, api


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.model_create_multi
    def create(self, vals_list):
        # Set by stock.picking._action_done for the two-step factory transfer:
        # sale_stock would add a "delivered" line to the sale order for the
        # move into transit. That line must not be created.
        if self.env.context.get('codeox_skip_sale_line') and self.env.context.get('skip_procurement'):
            return self.browse()
        return super().create(vals_list)
