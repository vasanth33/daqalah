from odoo import models, fields, api

# class PosOrder(models.Model):
#     _inherit = 'pos.order'
#     _check_company_auto = False
#
#
#     def _create_order_picking(self):
#         self.ensure_one()
#         if self.shipping_date:
#             self.sudo().lines._launch_stock_rule_from_pos_order_lines()
#         else:
#             if self._should_create_picking_real_time():
#                 # branch = self.env.user.branch_id if self.env.user.branch_id else False 
#                 company_id = self.env.user.company_id if self.env.user.company_id else False
#                 # picking_type = self.env['stock.picking.type'].search([('branch_id','=',company_id.id),('code','=','outgoing'),('sequence_code','=','POS')],limit=1)    
#                 picking_type = self.env['stock.picking.type'].search([('company_id','=',company_id.id),('code','=','outgoing'),('sequence_code','=','POS')],limit=1)    
#
#                 if self.partner_id.property_stock_customer:
#                     destination_id = self.partner_id.property_stock_customer.id
#                 elif not picking_type or not picking_type.default_location_dest_id:
#                     destination_id = self.env['stock.warehouse']._get_partner_locations()[0].id
#                 else:
#                     destination_id = picking_type.default_location_dest_id.id
#
#                 pickings = self.env['stock.picking']._create_picking_from_pos_order_lines(destination_id, self.lines, picking_type, self.partner_id)
#                 pickings.write({'pos_session_id': self.session_id.id, 'pos_order_id': self.id, 'origin': self.name})


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    discount_amount = fields.Float(
        string="Discount Amount",
        compute="_compute_discount_amount",
        store=True
    )

    @api.depends('price_unit', 'qty', 'price_subtotal_incl')
    def _compute_discount_amount(self):
        for line in self:
            # Total price based on unit price
            total_unit_price = line.product_id.list_price * line.qty
            # Difference between unit price total and subtotal including taxes
            line.discount_amount = total_unit_price - line.price_subtotal_incl

