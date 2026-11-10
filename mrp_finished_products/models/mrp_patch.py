from odoo import models, fields, api, _
import random
import string
from datetime import datetime, timedelta
import logging
_logger = logging.getLogger(__name__)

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
    is_direct = fields.Boolean(copy=False, default=True)
    master_name = fields.Char()
    

    def action_print_job_sheet(self):
        for record in self:
            if record.state == 'progress':
                record.state = 'cutting'
                record.sale_id.sudo().product_state = 'cutting'
        return self.env.ref('mrp_finished_products.action_report_job_sheet').sudo().report_action(self)

    def _generate_unique_barcode(self):
        existing_barcodes = set(self.env['product.product'].search([]).mapped('custom_barcode'))
        while True:
            barcode = ''.join(random.choices(string.digits, k=13))
            if barcode not in existing_barcodes:
                return barcode

    def generate_custom_barcode(self, product_name, customer_name, bill_number, phone, add_random=False):
        parts = product_name.split('-')
        if len(parts) > 1:
            first_part = parts[0].upper()
            second_part = parts[1].upper()
            modified_first = first_part[:2]
            trimmed_product_name = f"{modified_first} -{second_part}"
        else:
            trimmed_product_name = product_name
        customer_clean = customer_name.strip()
        bill_number_str = str(bill_number).upper()
        random_suffix = ''
        if add_random:
            random_suffix = '-' + ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
        barcode = f"{trimmed_product_name}/{customer_clean}/{bill_number_str}{random_suffix}/{phone}"
        return barcode

    def _convert_to_unique_product(self, new_product, qty):
        """Swap `qty` of the MO's generic finished product for `new_product`
        in the MO's finished location, using two done stock moves via the
        production location so the swap is traceable in Moves Analysis and
        valuation stays consistent (no direct stock.quant writes).
        """
        self.ensure_one()
        if not qty or qty <= 0:
            return self.env['stock.move']
        generic = self.product_id
        stock_loc = self.location_dest_id
        prod_loc = self.production_location_id or \
            generic.with_company(self.company_id).property_stock_production
        unit_cost = generic.with_company(self.company_id).standard_price
        if unit_cost and not new_product.standard_price:
            new_product.with_company(self.company_id).sudo().standard_price = unit_cost

        def _vals(product, src, dst, price_unit=0.0):
            return {
                'name': _('%(mo)s: %(generic)s → %(unique)s',
                          mo=self.name, generic=generic.display_name,
                          unique=new_product.display_name),
                'origin': self.name,
                'product_id': product.id,
                'product_uom': product.uom_id.id,
                'product_uom_qty': qty,
                'location_id': src.id,
                'location_dest_id': dst.id,
                'company_id': self.company_id.id,
                'price_unit': price_unit,
                'picked': True,
                'move_line_ids': [(0, 0, {
                    'product_id': product.id,
                    'product_uom_id': product.uom_id.id,
                    'quantity': qty,
                    'location_id': src.id,
                    'location_dest_id': dst.id,
                    'company_id': self.company_id.id,
                    'picked': True,
                })],
            }

        moves = self.env['stock.move'].sudo().create([
            _vals(generic, stock_loc, prod_loc),
            _vals(new_product, prod_loc, stock_loc, price_unit=unit_cost),
        ])
        moves._action_done()
        return moves

    def button_mark_done(self):
        for mo in self:
            if not mo.qty_producing:
                mo.qty_producing = mo.product_qty
    
            draft_moves = (mo.move_finished_ids | mo.move_raw_ids).filtered(
                lambda m: m.state == 'draft'
            )
            if draft_moves:
                draft_moves._action_confirm()
                mo.move_raw_ids.filtered(
                    lambda m: m.state == 'confirmed'
                )._action_assign()
    
            mo._set_qty_producing()
    
        res = super(MrpProduction, self.with_context(
            skip_immediate=True,
            skip_backorder=True,
            skip_consumption=True,
        )).button_mark_done()
    
        finished_line_model = self.env['manufacturing.finished.line']
        product_model = self.env['product.product']
        stock_picking = self.env['stock.picking']
    
        for mo in self:
            source = mo.origin
            sale_order_id = False
            company_id = False
    
            if source:
                sale_order_id = self.env['sale.order'].sudo().search([
                    ('name', '=', source)
                ], limit=1)
    
            if sale_order_id:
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
                            picking.unlink()
                        elif mto_moves:
                            mto_moves.unlink()
    
                new_products = []
                unit_price = 0.0
                due_amount = 0.0
                prod_lst = []
    
                payment = self.env['account.payment'].sudo().search([
                    ('partner_id', '=', sale_order_id.partner_id.id),
                    ('state', '!=', 'draft'),
                    ('payment_type', '=', 'inbound'),
                    ('sale_order_id', '=', sale_order_id.id)
                ], limit=1)
                if payment:
                    due_amount = sale_order_id.amount_total - payment.amount
                    unit_price = due_amount / int(mo.qty_producing)
                else:
                    unit_price = sale_order_id.amount_total / int(mo.qty_producing)
    
                barcode = self.generate_custom_barcode(
                    mo.product_id.name,
                    sale_order_id.partner_id.name,
                    sale_order_id.bill_number,
                    sale_order_id.partner_id.phone or sale_order_id.partner_id.mobile
                )
                sale_order_id.barcode = barcode
                sale_order_id.total_qty = mo.qty_producing
                sale_order_id.product_state = 'ready_to_dispatch'
    
                template = mo.product_id.product_tmpl_id
                route = self.env.ref('purchase_stock.route_warehouse0_buy')
                categ = self.env['pos.category'].sudo().search([
                    ('name', '=', 'Kandura Items')
                ], limit=1)
                name = f"{template.name} - {sale_order_id.partner_id.name} - {sale_order_id.bill_number_full} - {sale_order_id.partner_id.phone}"
    
                new_product = product_model.sudo().create({
                    'name': name,
                    'type': 'consu',
                    'barcode': barcode,
                    'custom_barcode': barcode,
                    'uom_id': 1,
                    'uom_po_id': 1,
                    'tracking': 'none',
                    'sale_ok': False,
                    'purchase_ok': False,
                    'lst_price': unit_price if unit_price > 0 else mo.product_id.lst_price,
                    'is_storable': True,
                    'is_new_product': True,
                    'taxes_id': False,
                    'supplier_taxes_id': False,
                    'pos_categ_ids': [(6, 0, [categ.id])] if categ else False,
                    'route_ids': [(6, 0, [route.id])],
                    'company_id': sale_order_id.company_id.id,
                })
                new_product.product_tmpl_id.list_price = unit_price
                new_product.lst_price = unit_price
    
                mo._convert_to_unique_product(new_product, mo.qty_producing)
                new_products.append(new_product)
    
                # ── Update existing finished lines or create new ones ─────────────
                existing_lines = finished_line_model.search([('mo_id', '=', mo.id)])
    
                if existing_lines:
                    existing_lines.write({
                        'name': new_product.name,
                        'barcode': new_product.custom_barcode,
                        'product_id': new_product.id,
                        'sale_order_id': sale_order_id.id,
                        'state': 'in_transit',
                        'date': datetime.today(),
                        'quantity': mo.qty_producing,
                    })
                    for line in existing_lines:
                        if line.barcode not in prod_lst:
                            prod_lst.append(line.barcode)
                else:
                    if new_product.custom_barcode not in prod_lst:
                        finished_line_model.create({
                            'name': new_product.name,
                            'barcode': new_product.custom_barcode,
                            'product_id': new_product.id,
                            'mo_id': mo.id,
                            'sale_order_id': sale_order_id.id,
                            'state': 'in_transit',
                            'date': datetime.today(),
                            'quantity': mo.qty_producing,
                        })
                        prod_lst.append(new_product.custom_barcode)
    
                factory_company = self.env['res.company'].search([
                    ('name', '=', 'FACTORY')
                ], limit=1)
                alain_stock_location = self.env['stock.location'].sudo().search([
                    ('usage', '=', 'internal'), ('barcode', '=', 'ALAINSTOCK')
                ], limit=1)
                abu_stock_location = self.env['stock.location'].sudo().search([
                    ('usage', '=', 'internal'), ('barcode', '=', 'ABUSTOCK')
                ], limit=1)
                factory_internal_picking_type = self.env['stock.picking.type'].sudo().search([
                    ('company_id', '=', factory_company.id), ('code', '=', 'internal')
                ], limit=1)
    
                if company_id.name == 'ABU DHABI':
                    store_delivery = stock_picking.sudo().create({
                        'picking_type_id': factory_internal_picking_type.id,
                        'partner_id': sale_order_id.partner_id.id,
                        'origin': mo.origin,
                        'sale_id': sale_order_id.id,
                        'location_id': mo.location_dest_id.id,
                        'location_dest_id': abu_stock_location.id,
                        'company_id': factory_company.id,
                        'is_processed': True,
                        'sequence': 1,
                        'show_in_list': True,
                        'is_factory': True,
                        'state': 'in_transit',
                        'mrp_id': mo.id,
                        'scheduled_date': sale_order_id.del_date,
                        'move_ids_without_package': [(0, 0, {
                            'name': p.name,
                            'product_id': p.id,
                            'product_uom_qty': mo.qty_producing,
                            'quantity': mo.qty_producing,
                            'product_uom': 1,
                            'location_id': mo.location_dest_id.id,
                            'location_dest_id': abu_stock_location.id,
                        }) for p in new_products]
                    })
                    store_delivery.write({'state': 'in_transit'})
                else:
                    delivery = stock_picking.sudo().create({
                        'picking_type_id': factory_internal_picking_type.id,
                        'partner_id': sale_order_id.partner_id.id,
                        'origin': mo.origin,
                        'sale_id': sale_order_id.id,
                        'location_id': mo.location_dest_id.id,
                        'location_dest_id': alain_stock_location.id,
                        'company_id': factory_company.id,
                        'scheduled_date': sale_order_id.del_date,
                        'is_processed': True,
                        'sequence': 1,
                        'show_in_list': True,
                        'is_factory': True,
                        'state': 'in_transit',
                        'mrp_id': mo.id,
                        'move_ids_without_package': [(0, 0, {
                            'name': p.name,
                            'product_id': p.id,
                            'product_uom_qty': mo.qty_producing,
                            'product_uom': 1,
                            'location_id': mo.location_dest_id.id,
                            'location_dest_id': alain_stock_location.id,
                        }) for p in new_products]
                    })
                    delivery.write({'state': 'in_transit', 'company_id': factory_company.id})
    
                # ── Quant cleanup for original product (SO-based MOs) ─────────────
                # Zero out original product quants FIRST, then add new_product stock
                # virt_prod_quants = self.env['stock.quant'].sudo().search([
                #     ('product_id', '=', mo.product_id.id),
                #     ('location_id.usage', '=', 'production'),
                #     ('quantity', '<', 0),
                # ])
                # if virt_prod_quants:
                #     virt_prod_quants.sudo().write({'quantity': 0})
                #
                # dfac_quants = self.env['stock.quant'].sudo().search([
                #     ('product_id', '=', mo.product_id.id),
                #     ('location_id', '=', mo.location_dest_id.id),
                #     ('quantity', '>', 0),
                # ])
                # if dfac_quants:
                #     dfac_quants.sudo().write({'quantity': 0})
    
            # ── State update ──────────────────────────────────────────────────────
            if mo.is_direct:
                mo.write({'state': 'done'})
            else:
                mo.write({'state': 'in_transit'})
                mo.sale_id.sudo().write({'product_state': 'in_transit'})
    
        return res

    def create(self, vals):
        production = super(MrpProduction, self).create(vals)
        if production.origin:
            sale_order_line = self.env['sale.order.line'].search([
                ('order_id.name', '=', production.origin)
            ], limit=1)
            operation_type = self.env['stock.picking.type'].search([
                ('code', '=', 'mrp_operation'),
                ('sequence_code', '=', 'MO'),
                ('barcode', '=', 'DFACMANUF')
            ], limit=1)
            if sale_order_line and sale_order_line.product_id.route_ids.filtered(
                lambda r: r.name in ('Make To Order', 'Replenish on Order (MTO)')
            ):
                production.is_direct = False
                production.qty_producing = sale_order_line.product_uom_qty
                production.product_qty = sale_order_line.product_uom_qty
                if operation_type:
                    production.picking_type_id = operation_type.id
                    production.company_id = operation_type.company_id.id
                    production.name = sale_order_line.order_id.bill_number_full
                    production.date_finished = sale_order_line.order_id.fcl_date
                    production.sale_id = sale_order_line.order_id.id
                    production.state = 'progress'
                    production.show_produce_all = False
                    production.show_produce = False
            else:
                production.is_direct = True
                if not production.bom_id:
                    bom = self.env['mrp.bom']._bom_find(
                        production.product_id,
                        picking_type=production.picking_type_id,
                        company_id=production.company_id.id,
                    )
                    if bom:
                        production.write({'bom_id': bom.id})
                        production._onchange_bom_id()
        else:
            production.is_direct = True
            if not production.bom_id:
                bom = self.env['mrp.bom']._bom_find(
                    production.product_id,
                    picking_type=production.picking_type_id,
                    company_id=production.company_id.id,
                )
                if bom:
                    production.write({'bom_id': bom.id})
                    production._onchange_bom_id()
        return production

    @api.depends('state', 'product_qty', 'qty_producing')
    def _compute_show_produce(self):
        for production in self:
            if not production.is_direct:
                if production.state == 'tailoring':
                    production.show_produce = False
                    production.show_produce_all = True
                else:
                    production.show_produce = False
                    production.show_produce_all = False
            else:
                if production.state == 'ready':
                    production.show_produce = False
                    production.show_produce_all = True
                    if not production.qty_producing:
                        production.qty_producing = production.product_qty
                else:
                    production.show_produce = False
                    production.show_produce_all = False

    def action_confirm(self):
        res = super(MrpProduction, self).action_confirm()
        for order in self:
            if order.is_direct:
                order.state = 'ready'
                order.show_produce = False
                order.show_produce_all = True
                if not order.qty_producing:
                    order.qty_producing = order.product_qty
            else:
                order.state = 'cutting'
        return res
