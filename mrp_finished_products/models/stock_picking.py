from odoo import models,fields,api,_
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_is_zero, float_compare

class BaseModel(models.AbstractModel):
    _inherit = 'base'

    def _check_company(self, fnames=None):
        """Bypass Odoo's company consistency check"""
        return True
    
class StockPicking(models.Model):
    _inherit = 'stock.picking'
    _check_company_auto = False
    
    is_processed = fields.Boolean()
    location_id = fields.Many2one(
        'stock.location', "Source Location",
        compute="_compute_location_id", store=True, precompute=True, readonly=False,check_company=False,
         required=True)
    location_dest_id = fields.Many2one(
        'stock.location', "Destination Location",
        compute="_compute_location_id", store=True, precompute=True, readonly=False,check_company=False,
         required=True)
    sequence = fields.Integer()
    show_in_list = fields.Boolean(
        string='Show in List',
    )
    is_factory = fields.Boolean()
    is_store = fields.Boolean()
    delivered_date = fields.Date()
    

    def action_confirm(self):
        for record in self:
            # self._check_company()
            record.mapped('package_level_ids').filtered(lambda pl: pl.state == 'draft' and not pl.move_ids).sudo()._generate_moves()
            # call `_action_confirm` on every draft move
            record.move_ids.filtered(lambda move: move.state == 'draft').sudo()._action_confirm()
    
            # run scheduler for moves forecasted to not have enough in stock
            record.move_ids.filtered(lambda move: move.state not in ('draft', 'cancel', 'done')).sudo()._trigger_scheduler()
        return True

    
    def _action_done(self):
        res = super()._action_done()
        move = False
        quantity = 1
        for record in self:
            if record.name and "POS" in record.name:
                for move in record.move_ids:
                    finished_product = self.env['manufacturing.finished.line'].sudo().search([('product_id','=',record.product_id.id)])
                    if finished_product:
                        sale_order = finished_product.sale_order_id
                        sale_order.product_state = 'delivered'
                        product_name = record.product_id.display_name.strip()
                        if '-' in product_name:
                            first_part = product_name.split('-')[0].strip()
                            second_part = product_name.split('-')[1].strip()  # Get text before '-'
                            words = first_part.split() + second_part.split() # Split into words
                            base_product_name = ' - '.join(words[:2])  # Take first 2 words
                        else:
                            words = product_name.split()
                            base_product_name = ' '.join(words[:2])
                            
                        matching_so_line = sale_order.order_line.filtered(
                            lambda sol: sol.product_id.name.strip().startswith(base_product_name)
                        )                
                        if matching_so_line:
                            so_line = matching_so_line[0]
                            move.write({'sale_line_id': so_line.id})  # Link move to the matched SO line
                            so_line.write({
                                # 'qty_delivered': so_line.qty_delivered + quantity,
                                 'qty_delivered': so_line.product_uom_qty,
    
                            })                
                        return res
        else:
            sale_order_lines_vals = []
            for move in self.move_ids:
                sale_order = move.picking_id.sale_id
                # Creates new SO line only when pickings linked to a sale order and
                # for moves with qty. done and not already linked to a SO line.
                if not sale_order \
                    or (move.location_dest_id.usage != 'customer' and not (move.location_id.usage == 'customer' and move.to_refund)) \
                    or move.sale_line_id \
                    or not move.picked:
                    continue
                product = move.product_id
                quantity = move.quantity
                if move.to_refund:
                    quantity *= -1
    
                so_line_vals = {
                    'move_ids': [(4, move.id, 0)],
                    'name': product.display_name,
                    'order_id': sale_order.id,
                    'product_id': product.id,
                    'product_uom_qty': 0,
                    'qty_delivered': quantity,
                    'product_uom': move.product_uom.id,
                }
                if product.invoice_policy == 'delivery':
                    # Check if there is already a SO line for this product to get
                    # back its unit price (in case it was manually updated).
                    so_line = sale_order.order_line.filtered(lambda sol: sol.product_id == product)
                    if so_line:
                        so_line_vals['price_unit'] = so_line[0].price_unit
                elif product.invoice_policy == 'order':
                    # No unit price if the product is invoiced on the ordered qty.
                    so_line_vals['price_unit'] = 0
                sale_order_lines_vals.append(so_line_vals)
    
            if sale_order_lines_vals:
                self.env['sale.order.line'].with_context(skip_procurement=True).create(sale_order_lines_vals)
        return res

    
    def button_validate(self):
        for record in self:
            existing_delivery = self.sudo().search([
                ('origin', '=', record.origin),
                ('is_store', '=', True),
                ('state', '!=', 'cancel'),
            ])
            if record.state =='done' and existing_delivery:
                continue 
            if record.sale_id and record.state != 'in_transit':
                sale_order = record.sudo().sale_id
                # Check if the sale order amount is fully paid
                # if sale_order.invoice_status != 'invoiced' or sale_order.amount_total > sale_order.amount_paid:
                if sale_order.balance > 0:
                    raise ValidationError(
                        'Cannot validate delivery! The order "%s" is not fully paid.\n'
                        'Total Amount: %s\n'
                        'Paid Amount: %s\n'
                        'Please ensure full payment before validating the delivery.' % (
                            sale_order.name,
                            sale_order.amount_total,
                            sale_order.amount_received
                        )
                    )            
            for i in record.move_ids_without_package:
                i.quantity = i.product_uom_qty 
            current_company = record.env.company
            if record.location_id.usage == 'transit' and record.location_dest_id.usage == 'internal':
                if current_company.name == 'FACTORY':
                    raise ValidationError('Person In Factory cannot be validate this Delivery !!!')
            finished_lines = self.env['manufacturing.finished.line'].sudo().search([
                ('state', '!=', 'delivered'),('sale_order_id','=',record.sudo().sale_id.name)
            ])
            related_pickings = self.sudo().search([
                    ('origin', '=', record.origin),
                ], order='sequence')        
            next_to_process = next((p.sequence for p in related_pickings if p.state not in ('done', 'cancel')),None)
            if next_to_process and related_pickings:
                for record in related_pickings:
                    if record.sequence == next_to_process:
                        record.show_in_list = True
            if not finished_lines:
                if record.is_store and record.state in ['assigned','done']:
                    record.sudo().sale_id.product_state = 'delivered' 
                if record.is_factory and record.state in ['assigned','done']:
                    record.sudo().sale_id.product_state = 'in_store' 
            mo = self.env['mrp.production'].search([('sale_id','=',record.sudo().sale_id.id)], limit=1)
            for line in finished_lines:
                if line.product_id.id in record.move_ids_without_package.mapped('product_id').ids:
                    # state = line.update_state_from_picking(self)
                    for picking in self:
                        if picking.location_dest_id.usage == 'internal' and picking.location_id.usage == 'internal':
                            line.state = 'in_store'
                            if mo:
                                mo.state = 'done'
                                mo.write({'state':'done'})        
                            # line.product_id.available_in_pos = True
                            # line.product_id.product_tmpl_id.available_in_pos = True
                            # line.product_id.write({'available_in_pos':True})
                            # line.product_id.product_tmpl_id.write({'available_in_pos':True})
                            line.sale_order_id.product_state = 'in_store' 
                        elif picking.location_dest_id.usage == 'internal' and picking.location_id.usage == 'transit':
                            line.state = 'in_store'
                            if mo:
                                mo.state = 'done'
                                mo.write({'state':'done'})        
                            # line.product_id.available_in_pos = True
                            # line.product_id.product_tmpl_id.available_in_pos = True
                            # line.product_id.write({'available_in_pos':True})
                            # line.product_id.product_tmpl_id.write({'available_in_pos':True})
                            line.sale_order_id.product_state = 'in_store' 
                        elif picking.location_id.usage == 'internal' and picking.location_dest_id.usage == 'customer':
                            # Store to customer
                            line.state = 'delivered'
                            line.product_id.available_in_pos = False
                            line.product_id.sale_ok = False
                            line.product_id.product_tmpl_id.available_in_pos = False
                            line.product_id.write({'available_in_pos':False,'sale_ok':False})
                            line.product_id.product_tmpl_id.write({'available_in_pos':False,'sale_ok':False})
                            line.sale_order_id.product_state = 'delivered' 
                        elif picking.location_id.usage == 'production' and picking.location_dest_id.usage == 'customer':
                            # Store to customer
                            line.state = 'delivered'
                            line.product_id.available_in_pos = False
                            line.product_id.sale_ok = False
                            line.product_id.product_tmpl_id.available_in_pos = False
                            line.product_id.write({'available_in_pos':False,'sale_ok':False})
                            line.product_id.product_tmpl_id.write({'available_in_pos':False,'sale_ok':False})
                            line.sale_order_id.product_state = 'delivered' 
    
                        elif picking.location_id.usage == 'production' and picking.location_dest_id.usage == 'internal':
                            if picking.company_id.name =='ABU DHABI':
                                line.state = 'in_transit'
                                line.sale_order_id.product_state = 'in_transit' 
                            else:
                                line.state = 'in_store'
                                line.sale_order_id.product_state = 'in_store' 
                                
                        elif picking.location_id.usage == 'production' and picking.location_dest_id.usage == 'transit':
                            # if picking.company_id.name =='ABU DHABI':
                            line.state = 'in_transit'
                            line.sale_order_id.product_state = 'in_transit' 
    
                        elif picking.location_dest_id.usage == 'transit' and picking.location_id.usage == 'internal':
                            # if picking.company_id.name =='ABU DHABI':
                            line.state = 'in_transit'
                            line.sale_order_id.product_state = 'in_transit' 
                            # else:
                            #     line.state = 'in_store'
                            #     line.sale_order_id.product_state = 'in_store' 
            if record.is_factory and record.state in ['in_transit','assigned']:
                new_picking = record.sudo().copy()
                sale_order_id = self.env['sale.order'].sudo().search([('name','=',record.origin)], limit=1) 
                cust_location = self.env.ref('stock.stock_location_customers')
                delivery_picking_type = self.env['stock.picking.type'].sudo().search([('company_id','=',sale_order_id.company_id.id),('code','=','outgoing'),('sequence_code','=','OUT')],limit=1)  
                
                if sale_order_id.company_id.name == 'ABU DHABI':   
                    location = self.env['stock.location'].sudo().search([('usage','=','internal'),('barcode','=','ABUSTOCK')],limit=1)
                elif sale_order_id.company_id.name == 'AL AIN':   
                    delivery_picking_type = self.env['stock.picking.type'].sudo().search([('company_id','=',sale_order_id.company_id.id),('code','=','outgoing'),('sequence_code','=','OUT')],limit=1)  
                    location = self.env['stock.location'].sudo().search([('usage','=','internal'),('barcode','=','ALAINSTOCK')],limit=1)
                else:
                    location = record.location_id                  
                new_picking.picking_type_id = delivery_picking_type
                new_picking.location_dest_id = cust_location.id
                new_picking.location_id = location.id
                new_picking.company_id = sale_order_id.company_id.id if sale_order_id else record.company_id.id
                new_picking.sudo().sale_id = sale_order_id if sale_order_id else False 
                new_picking.is_factory = False
                new_picking.is_store = True
                new_picking.show_in_list = True
                new_picking.state = 'assigned'
                new_picking.scheduled_date = sale_order_id.del_date if sale_order_id else False
                for line in new_picking.move_ids_without_package:
                    line.quantity = line.product_uom_qty
                mo = self.env['mrp.production'].search([('sale_id','=',sale_order_id.id)], limit=1)
                if mo:
                    mo.state = 'done'
                    mo.write({'state':'done'})
            record.delivered_date = fields.Date.today()        
        return super().button_validate()

    @api.model
    def _create_picking_from_pos_order_lines(self, location_dest_id, lines, picking_type, partner=False):
        """We'll create some picking based on order_lines"""

        pickings = self.env['stock.picking']
        stockable_lines = lines.filtered(lambda l: l.product_id.type == 'consu' and not float_is_zero(l.qty, precision_rounding=l.product_id.uom_id.rounding))
        if not stockable_lines:
            return pickings
        positive_lines = stockable_lines.filtered(lambda l: l.qty > 0)
        negative_lines = stockable_lines - positive_lines
        # branch = self.env.user.branch_id if self.env.user.branch_id else False 
        company_id = self.env.user.company_id if self.env.user.company_id else False
        # picking_type = self.env['stock.picking.type'].search([('branch_id','=',branch.id),('code','=','outgoing'),('sequence_code','=','POS')],limit=1)
        picking_type = self.env['stock.picking.type'].search([('company_id','=',company_id.id),('code','=','outgoing'),('sequence_code','=','POS')],limit=1)    

        if positive_lines:
            location_id = picking_type.default_location_src_id.id
            positive_picking = self.env['stock.picking'].create(
                self._prepare_picking_vals(partner, picking_type, location_id, location_dest_id)
            )
            positive_picking._create_move_from_pos_order_lines(positive_lines)
            for line in positive_picking.move_ids_without_package:
                if line.product_id.is_new_product:
                    finished_products = self.env['manufacturing.finished.line'].search([('product_id','=',line.product_id.id)],limit=1)
                    finished_products.write({'state':'delivered'})
                    if finished_products.sale_order_id:
                        finished_products.sale_order_id.write({'product_state':'delivered'})
                    line.product_id.write({'sale_ok':False,'purchase_ok':False,'active':False,'available_in_pos':False})
                    line.product_id.product_tmpl_id.write({'sale_ok':False,'purchase_ok':False,'active':False,'available_in_pos':False})
            self.env.flush_all()
            try:
                with self.env.cr.savepoint():
                    positive_picking._action_done()
            except (UserError, ValidationError):
                pass

            pickings |= positive_picking
        if negative_lines:
            if picking_type.return_picking_type_id:
                return_picking_type = picking_type.return_picking_type_id
                return_location_id = return_picking_type.default_location_dest_id.id
            else:
                return_picking_type = picking_type
                return_location_id = picking_type.default_location_src_id.id

            negative_picking = self.env['stock.picking'].create(
                self._prepare_picking_vals(partner, return_picking_type, location_dest_id, return_location_id)
            )
            negative_picking._create_move_from_pos_order_lines(negative_lines)
            for line in negative_picking.move_ids_without_package:
                if line.product_id.is_new_product:
                    finished_products = self.env['manufacturing.finished.line'].search([('product_id','=',line.product_id.id)],limit=1)
                    finished_products.write({'state':'delivered'})
                    line.product_id.write({'sale_ok':False,'purchase_ok':False,'active':False,'available_in_pos':False})
                    line.product_id.product_tmpl_id.write({'sale_ok':False,'purchase_ok':False,'active':False,'available_in_pos':False})
            self.env.flush_all()
            try:
                with self.env.cr.savepoint():
                    negative_picking._action_done()
            except (UserError, ValidationError):
                pass
            pickings |= negative_picking
        return pickings


class StockRule(models.Model):
    _inherit = 'stock.rule'
    _check_company_auto = False

    location_dest_id = fields.Many2one('stock.location', 'Destination Location', required=True, check_company=False, index=True)
    location_src_id = fields.Many2one('stock.location', 'Source Location', check_company=False, index=True)
    picking_type_id = fields.Many2one(
        'stock.picking.type', 'Operation Type',
        required=True, check_company=False,
        domain="[('code', '=?', picking_type_code_domain)]")
    warehouse_id = fields.Many2one('stock.warehouse', 'Warehouse', check_company=False, index=True)        


    def _should_auto_confirm_procurement_mo(self, p):
        return False
        return (not p.orderpoint_id and p.move_raw_ids) or (p.move_dest_ids.procure_method != 'make_to_order' and not p.move_raw_ids and not p.workorder_ids)


class StockMove(models.Model):
    """inherited stock.move"""
    _inherit = 'stock.move'


    def _sanity_check_for_valuation(self):
        for move in self:
            return True
            # Apply restrictions on the stock move to be able to make
            # consistent accounting entries.
            if move._is_in() and move._is_out():
                raise UserError(_("The move lines are not in a consistent state: some are entering and other are leaving the company."))
            company_src = move.mapped('move_line_ids.location_id.company_id')
            company_dst = move.mapped('move_line_ids.location_dest_id.company_id')
            try:
                if company_src:
                    company_src.ensure_one()
                if company_dst:
                    company_dst.ensure_one()
            except ValueError:
                raise UserError(_("The move lines are not in a consistent states: they do not share the same origin or destination company."))
            if company_src and company_dst and company_src.id != company_dst.id:
                raise UserError(_("The move lines are not in a consistent states: they are doing an intercompany in a single step while they should go through the intercompany transit location."))

