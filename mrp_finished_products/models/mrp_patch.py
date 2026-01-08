from odoo import models, fields,api
import random
import string
from datetime import datetime, timedelta

class MrpProduction(models.Model):
    _inherit = 'mrp.production'
    _check_company_auto = False

    finished_product_line_ids = fields.One2many(
        'manufacturing.finished.line',
        'mo_id',
        string="Finished Products"
    )
    sale_id = fields.Many2one('sale.order')
    tailor_id = fields.Many2one('hr.employee', string='Tailor', domain="[('is_tailor','=',True)]")

    

    def action_print_job_sheet(self):
        for record in self:
            record.state = 'cutting'
            record.sale_id.product_state = 'cutting'
        return self.env.ref('mrp_finished_products.action_report_job_sheet').report_action(self)

    def _generate_unique_barcode(self):
        existing_barcodes = set(self.env['product.product'].search([]).mapped('barcode'))
        while True:
            barcode = ''.join(random.choices(string.digits, k=13))
            if barcode not in existing_barcodes:
                return barcode


    def generate_custom_barcode(self,product_name, customer_name, bill_number,phone, add_random=False):
        """
        Generate a custom barcode in the format: XX-L/CustomerName/BillNumber
        Example: EM-L/Vasanth R/DBR100
        """
        parts = product_name.split('-')
        if len(parts) > 1:
            first_part = parts[0].upper()  # 'testin'
            second_part = parts[1].upper()  # 'EXE'
            modified_first = first_part[:2]  # First 2 letters
            trimmed_product_name = f"{modified_first} -{second_part}"
        else:
            trimmed_product_name = product_name  # No '
        customer_clean = customer_name.strip()
    
        # Bill number uppercase
        bill_number_str = str(bill_number).upper()
    
        # Optionally add random part for uniqueness
        random_suffix = ''
        if add_random:
            random_suffix = '-' + ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    
        # Combine parts
        barcode = f"{trimmed_product_name}/{customer_clean}/{bill_number_str}{random_suffix}/{phone}"
        return barcode

    def button_mark_done(self):
        finished_line_model = self.env['manufacturing.finished.line']
        product_model = self.env['product.product']
        stock_picking = self.env['stock.picking']
        stock_move = self.env['stock.move']
        res = super().button_mark_done()
        for mo in self:
            # Remove existing draft delivery orders
            source = mo.origin 
            sale_order_id = False
            sale_order_id = self.env['sale.order'].sudo().search([('name','=',source)],limit=1)
            if sale_order_id:
                # branch_code = sale_order_id.branch_id.code
                company_id = sale_order_id.company_id 
                deliveries = self.env['stock.picking'].sudo().search([
                    ('sale_id', '=', sale_order_id.id),
                ])
                route_mto = self.env.ref('mrp.route_warehouse0_manufacture')
                for picking in deliveries:
                    if not picking.is_processed:
                        picking.state = 'draft'
                        mto_moves = picking.move_ids_without_package.filtered(
                        lambda m: route_mto in m.product_id.route_ids
                        )
                        if len(mto_moves) == len(picking.move_ids_without_package):
                        # All lines are MTO → delete the delivery
                            picking.unlink()
                        elif mto_moves:
                            mto_moves.unlink()                        
            # Create new products and finished lines
            if mo.finished_product_line_ids:
                continue
            transit_location = self.env['stock.location'].sudo().search([('name','=','Transit')],limit=1)
            new_products = []
            unit_price = 0.0
            due_amount = 0.0
            barcode = ''
            prod_lst= []
            if sale_order_id:
                payment = self.env['account.payment'].sudo().search([
                    ('partner_id', '=', sale_order_id.partner_id.id),
                    ('state', '!=', 'draft'),
                    ('payment_type', '=', 'inbound'),
                    ('sale_order_id','=',sale_order_id.id)
                ],limit=1)
                if payment:
                    due_amount = sale_order_id.amount_total -  payment.amount     
                    unit_price = due_amount / int(mo.qty_producing)
                else:
                    unit_price = sale_order_id.amount_total / int(mo.qty_producing)    
                barcode = self.generate_custom_barcode(mo.product_id.name,sale_order_id.partner_id.name,sale_order_id.bill_number,sale_order_id.partner_id.phone or sale_order_id.partner_id.mobile)
                sale_order_id.barcode = barcode
                sale_order_id.total_qty = mo.qty_producing
                sale_order_id.product_state ='ready_to_dispatch' 
            # for i in range(int(mo.qty_producing)):
            # barcode = self._generate_unique_barcode()
            template = mo.product_id.product_tmpl_id
            route = self.env.ref('purchase_stock.route_warehouse0_buy')
            categ = self.env['pos.category'].sudo().search([('name','=','Kandura Items')],limit=1)
            if sale_order_id:
                name = f"{template.name} - {sale_order_id.partner_id.name} - {sale_order_id.bill_number_full} - {sale_order_id.partner_id.phone}"
            else:
                name = f"{template.name}"
            if sale_order_id:
                new_product = product_model.sudo().create({
                    'name': name,
                    'type': 'consu',
                    'barcode': barcode,
                    'uom_id': 1,
                    'uom_po_id': 1,
                    'tracking': 'none',
                    'sale_ok':False,
                    'purchase_ok':False,
                    'lst_price':unit_price if unit_price > 0 else mo.product_id.lst_price,
                    # 'available_in_pos':True,
                    'is_storable':True,
                    'is_new_product':True,
                    'taxes_id': False,
                    'supplier_taxes_id': False,
                    'pos_categ_ids':[(6, 0, [categ.id])] if categ else False,
                    'route_ids': [(6, 0, [route.id])],
                    'company_id':sale_order_id.company_id.id,
                })
                new_product.product_tmpl_id.list_price = unit_price
                new_product.lst_price = unit_price
                self.env['stock.quant'].create({
                    'product_id': new_product.id,
                    'location_id': mo.location_dest_id.id,
                    'quantity': mo.qty_producing,
                })
                new_products.append(new_product)
                if new_product.barcode not in prod_lst:
                    finished_line_model.create({
                        'name': new_product.name,
                        'barcode': new_product.barcode,
                        'product_id': new_product.id,
                        'mo_id': mo.id,
                        'sale_order_id': sale_order_id.id if sale_order_id else False,
                        'state': 'in_transit',
                        'date': datetime.today(),
                        'quantity':mo.qty_producing,
                        'tailor_id':mo.tailor_id.id,
                    })
                    prod_lst.append(new_product.barcode)   
            factory_company = self.env['res.company'].search([('name','=','FACTORY')], limit=1)         
            picking_type = self.env.ref('stock.picking_type_out')        
            transit_picking_type = self.env.ref('stock.picking_type_internal')
            cust_location = self.env.ref('stock.stock_location_customers')
            alain_stock_location = self.env['stock.location'].sudo().search([('usage','=','internal'),('barcode','=','ALAINSTOCK')],limit=1)
            abu_stock_location = self.env['stock.location'].sudo().search([('usage','=','internal'),('barcode','=','ABUSTOCK')],limit=1)
            delivery_picking_type = self.env['stock.picking.type'].sudo().search([('company_id','=',sale_order_id.company_id.id),('code','=','outgoing'),('sequence_code','=','OUT')],limit=1)
            internal_picking_type = self.env['stock.picking.type'].sudo().search([('company_id','=',sale_order_id.company_id.id),('code','=','internal')],limit=1)
            mo_internal_picking_type = self.env['stock.picking.type'].sudo().search([('company_id','=',mo.company_id.id),('code','=','internal')],limit=1)
            factory_internal_picking_type = self.env['stock.picking.type'].sudo().search([('company_id','=',factory_company.id),('code','=','internal')],limit=1)
            # if branch_code == 'ABU': 
            if company_id.name == 'ABU DHABI':     
                # transit_delivery = stock_picking.sudo().create({
                #     'picking_type_id': mo_internal_picking_type.id,
                #     'partner_id':sale_order_id.partner_id.id if sale_order_id else False,
                #     'origin': mo.origin,
                #     'sale_id':sale_order_id.id,
                #     'location_id': self.location_dest_id.id,
                #     'location_dest_id': transit_location.id if transit_location else False,
                #     # 'branch_id':sale_order_id.branch_id.id,
                #     'company_id':mo.company_id.id,
                #     'is_processed':True,
                #     'sequence':1,
                #     'show_in_list':True,
                #     'mrp_id':mo.id,
                #     'state':'draft',
                #     'move_ids_without_package': [(0, 0, {
                #         'name': p.name,
                #         'product_id': p.id,
                #         'product_uom_qty': mo.qty_producing,
                #         'product_uom': 1,
                #         'location_id': self.location_dest_id.id,
                #         'location_dest_id': transit_location.id if transit_location else False,
                #     }) for p in new_products]
                # })
                #
                # transit_delivery.write({'state':'draft'}) 
                store_delivery = stock_picking.sudo().create({
                    'picking_type_id': factory_internal_picking_type.id,
                    'partner_id':sale_order_id.partner_id.id if sale_order_id else False,
                    'origin': mo.origin,
                    'sale_id':sale_order_id.id,
                    'location_id': self.location_dest_id.id,
                    'location_dest_id': abu_stock_location.id,
                    # 'branch_id':sale_order_id.branch_id.id,
                    'company_id':factory_company.id,
                    'is_processed':True,
                    'sequence':1,
                    'show_in_list':True,
                    'is_factory':True,
                    'state':'in_transit',
                    'mrp_id':mo.id,
                    'scheduled_date':sale_order_id.del_date,
                    'move_ids_without_package': [(0, 0, {
                        'name': p.name,
                        'product_id': p.id,
                        'product_uom_qty': mo.qty_producing,
                        'quantity':mo.qty_producing,
                        'product_uom': 1,
                        'location_id': self.location_dest_id.id,
                        'location_dest_id': abu_stock_location.id,
                    }) for p in new_products]
                })
                store_delivery.write({'state':'in_transit'}) 
                # cust_delivery = stock_picking.sudo().create({
                #     'picking_type_id': delivery_picking_type.id,
                #     'partner_id':sale_order_id.partner_id.id if sale_order_id else False,
                #     'origin': mo.origin,
                #     'sale_id':sale_order_id.id,
                #     'location_id': abu_stock_location.id,
                #     'location_dest_id': cust_location.id,
                #     # 'branch_id':sale_order_id.branch_id.id,
                #     'company_id':sale_order_id.company_id.id,
                #     'is_processed':True,
                #     'sequence':2,
                #     'show_in_list':False,
                #     'state':'waiting',
                #     'mrp_id':mo.id,
                #     'move_ids_without_package': [(0, 0, {
                #         'name': p.name,
                #         'product_id': p.id,
                #         'product_uom_qty': mo.qty_producing,
                #         'product_uom': 1,
                #         'location_id': abu_stock_location.id,
                #         'location_dest_id': cust_location.id,
                #     }) for p in new_products]
                # })                
            quant = self.env['stock.quant'].sudo().search([('product_id','=',mo.product_id.id),('location_id','=', mo.location_dest_id.id)],limit=1)
            quant.quantity -= mo.product_qty
            # if branch_code != 'ABU': 
            if company_id.name != 'ABU DHABI':     
                delivery = stock_picking.sudo().create({
                    'picking_type_id': internal_picking_type.id,
                    'partner_id':sale_order_id.partner_id.id if sale_order_id else False,
                    'origin': mo.origin,
                    'sale_id':sale_order_id.id,
                    'location_id': self.location_dest_id.id,
                    'location_dest_id': alain_stock_location.id,
                    # 'branch_id':sale_order_id.branch_id.id,
                    'company_id':sale_order_id.company_id.id,
                    'scheduled_date':sale_order_id.del_date,
                    'is_processed':True,
                    'sequence':1,
                    'show_in_list':True,
                    'is_factory':True,
                    'state':'draft',
                    'state':'in_transit',
                    'mrp_id':mo.id,
                    'move_ids_without_package': [(0, 0, {
                        'name': p.name,
                        'product_id': p.id,
                        'product_uom_qty': mo.qty_producing,
                        'product_uom': 1,
                        'location_id': self.location_dest_id.id,
                        'location_dest_id': alain_stock_location.id,
                    }) for p in new_products]
                })
                delivery.write({'state':'in_transit'}) 
            #     cust_delivery = stock_picking.sudo().create({
            #         'picking_type_id': delivery_picking_type.id,
            #         'partner_id':sale_order_id.partner_id.id if sale_order_id else False,
            #         'origin': mo.origin,
            #         'sale_id':sale_order_id.id,
            #         'location_id': alain_stock_location.id,
            #         'location_dest_id': cust_location.id,
            #         # 'branch_id':sale_order_id.branch_id.id,
            #         'company_id':sale_order_id.company_id.id,
            #         'is_processed':True,
            #         'sequence':2,
            #         'show_in_list':False,
            #         'mrp_id':mo.id,
            #         'state':'waiting',
            #         'move_ids_without_package': [(0, 0, {
            #             'name': p.name,
            #             'product_id': p.id,
            #             'product_uom_qty': mo.qty_producing,
            #             'product_uom': 1,
            #             'location_id': alain_stock_location.id,
            #             'location_dest_id': cust_location.id,
            #         }) for p in new_products]
            # })

                # if branch_code == 'ABU':
                # if company_id.name == 'ABU DHABI':     
                #     delivery.write({'state':'waiting'}) 
                # else:
                #     delivery.write({'state':'draft'})  
            mo.write({'state':'in_transit'})
            mo.sale_id.write({'product_state':'in_transit'})             
        return res

    def create(self, vals):
        production = super(MrpProduction, self).create(vals)
        if production.origin:
            sale_order_line = self.env['sale.order.line'].search([('order_id.name', '=', production.origin)], limit=1)
            mto_route = self.env.ref('stock.route_warehouse0_mto', raise_if_not_found=False)
            operation_type = self.env['stock.picking.type'].search([('code','=','mrp_operation'),('sequence_code','=','MO'),('barcode','=','DFACMANUF')],limit=1)
            if sale_order_line and sale_order_line.product_id.route_ids.filtered(lambda r: r.name == 'Make To Order' or r.name == 'Replenish on Order (MTO)'):
                production.qty_producing = sale_order_line.product_uom_qty
                production.product_qty = sale_order_line.product_uom_qty
                if operation_type:
                    production.picking_type_id = operation_type.id 
                    production.company_id = operation_type.company_id.id
                    production.name = sale_order_line.order_id.bill_number_full
                    production.date_finished = sale_order_line.order_id.fcl_date
                    production.sale_id = sale_order_line.order_id.id
                    production.state = 'progress'
                    production.write({'show_produce_all':False})
                    production.show_produce_all = False
        return production

    @api.depends('state', 'product_qty', 'qty_producing')
    def _compute_show_produce(self):
        for production in self:
            if production.state == 'progress':
                production.show_produce = False
                production.show_produce_all = False
            elif production.state == 'tailoring':
                production.show_produce = True
                production.show_produce_all = False
            else:
                production.show_produce = False
                production.show_produce_all = False
            # state_ok = production.state in ('confirmed', 'progress', 'to_close')
            # qty_none_or_all = production.qty_producing in (0, production.product_qty)
            # production.show_produce_all = state_ok and qty_none_or_all
            # production.show_produce = state_ok and not qty_none_or_all

    def action_confirm(self):
        res = super(MrpProduction, self).action_confirm()
        for order in self:
            order.state = 'cutting'    
        return res

