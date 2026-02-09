from odoo import models, fields,api,_
from odoo.exceptions import ValidationError,UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'
    

    finished_product_line_ids = fields.One2many(
        'manufacturing.finished.line',
        'sale_order_id',
        string="Finished Products"
    )
    bill_number = fields.Char(readonly=True)
    bill_number_value = fields.Char(required=True)
    sales_person_id = fields.Many2one('hr.employee',domain="[('is_sales_person', '=', True)]")
    fcl_date = fields.Date('FCL Date')
    del_date = fields.Date('DEL Date')
    barcode = fields.Char()
    product_state = fields.Selection([
        ('stitching', 'Stitching'),
        ('cutting', 'Cutting'),
        ('tailoring', 'Tailoring'),
        ('in_transit', 'In-Transit'),
        ('ready', 'Ready'),
        ('progress', 'In-Progress'),
        ('ready_to_dispatch', 'Ready To Dispatch'),
        ('in_transit', 'In Transit'),
        ('in_store', 'In Store'),
        ('delivered', 'Delivered')
    ], string="State")
    phone = fields.Char(related='partner_id.phone')
    expected_qty = fields.Integer()
    total_qty = fields.Integer()
    amount_advance = fields.Float()
    amount_received = fields.Float(compute='_compute_amount_received',store=True)
    balance = fields.Float(compute='_compute_balance',store=True)
    bill_number_full = fields.Char(
        string='Full Bill Number',
        compute='_compute_bill_number_full',
        store=True
    )
    state = fields.Selection(selection_add=[
        ('in_approval', 'In Approval'),
    ])

    def action_send_for_approval(self):
        """Salesperson sends confirmed sale order for approval."""
        for order in self:
            if order.state != 'sale':
                raise UserError(_("You can only send confirmed Sale Orders for approval."))
            order.write({'state': 'in_approval'})
        return True

    def action_approve_order(self):
        """Approver approves, sending back to sale state."""
        for order in self:
            if not self.env.user.has_group('mrp_finished_products.group_sale_approver'):
                raise UserError(_("You are not authorized to approve Sale Orders."))
            order.write({'state': 'sale'})
        return True

    def write(self, vals):
        """Restrict modifications for non-approvers when state = sale or in_approval."""
        current_user = self.env.user
        is_approver = current_user.has_group('mrp_finished_products.group_sale_approver')
        for rec in self:
            # if rec.state in ['sale', 'in_approval'] and not self.env.user.has_group('mrp_finished_products.group_sale_approver'):
            #     raise UserError(_("You cannot modify a confirmed or approval-pending Sale Order."))
            
            if rec.state in ('sale', 'in_approval') and not is_approver:
                # Allow sending for approval only (sale → in_approval)
                #if 'state' in vals and vals.get('state') == 'in_approval':
                    #continue
                # Allow chatter updates
                safe_fields = {'message_follower_ids', 'activity_ids', 'activity_state'}
                restricted_fields = set(vals.keys()) - safe_fields
                #if restricted_fields:
                    #raise UserError(_("You cannot modify a confirmed or approval-pending Sale Order."))

            if rec.state in ('sale', 'done'):
                # Allow only System Admin
                if not self.env.user.has_group('base.group_system'):
                    # Allow chatter only
                    allowed_fields = {
                        'message_follower_ids',
                        'message_ids',
                        'activity_ids'
                    }
                    blocked = set(vals) - allowed_fields
                    # if blocked:
                    #     raise UserError(_(
                    #         "Only the Administrator can modify a confirmed Sale Order.\n\n"
                    #         "Please contact the system administrator."
                    #     ))
        return super(SaleOrder, self).write(vals)
    
    def action_cancel(self):
        """Restrict cancel for non-approvers."""
        for order in self:
            if order.state in ('sale', 'in_approval') and not self.env.user.has_group('mrp_finished_products.group_sale_approver'):
                raise UserError(_("Only approvers can cancel confirmed or approval-pending Sale Orders."))
        return super(SaleOrder, self).action_cancel()


    @api.depends('bill_number', 'bill_number_value')
    def _compute_bill_number_full(self):
        for order in self:
            if order.bill_number and order.bill_number_value:
                order.bill_number_full = f"{order.bill_number}-{order.bill_number_value}"
                existing = self.search([
                    ('company_id', '=', order.company_id.id),
                    ('bill_number_full', '=', order.bill_number_full),
                    ('id', '!=', order.id),
                ], limit=1)
                if existing:
                    raise ValidationError(
                        f"The bill number '{order.bill_number}-{order.bill_number_value}' already exists for branch '{order.company_id.name}'."
                    )
            else:
                # Handle cases where one of the fields may be empty
                order.bill_number_full = order.bill_number_value or order.bill_number or ''
                
                    
    
    def action_view_delivery(self):
        return self._get_action_view_picking(self.picking_ids)

    def _get_action_view_picking(self, pickings):
        '''
        This function returns an action that display existing delivery orders
        of given sales order ids. It can either be a in a list or in a form
        view, if there is only one delivery order to show.
        '''
        action = self.env["ir.actions.actions"]._for_xml_id("stock.action_picking_tree_all")

        if len(pickings) > 1:
            action['domain'] = [('id', 'in', pickings.ids),('show_in_list','=',True)]
        elif pickings:
            form_view = [(self.env.ref('stock.view_picking_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state,view) for state,view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = pickings.id
        # Prepare the context.
        picking_id = pickings.filtered(lambda l: l.picking_type_id.code == 'outgoing')
        if picking_id:
            picking_id = picking_id[0]
        else:
            picking_id = pickings[0]
        action['context'] = dict(default_partner_id=self.partner_id.id, default_picking_type_id=picking_id.picking_type_id.id, default_origin=self.name, default_group_id=picking_id.group_id.id)
        return action

    
    @api.model
    def default_get(self, fields_list):
        """Auto-fill bill number when a new sale order is opened."""
        res = super(SaleOrder, self).default_get(fields_list)
        company = self.env.company  # current user's active company
        seq_code = False
        if company.name.strip().upper() == 'ABU DHABI':
            seq_code = 'bill.number.abu.dhabi'
        elif company.name.strip().upper() == 'AL AIN':
            seq_code = 'bill.number.al.ain'
        if seq_code:
            res['bill_number'] = self.env['ir.sequence'].sudo().search([('code','=',seq_code)]).prefix
        return res

    def _get_default_sales_person(self):
        return self.env['hr.employee'].search(
            [('department_id.name', '=', 'Sales Team')],
            limit=1
        )
        
    @api.depends('amount_total','amount_advance','invoice_ids.amount_total')
    def _compute_amount_received(self):
        for record in self:
            # payment_ids = self.env['account.payment'].search([('bill_number', '=', record.bill_number)])
            # sale_total = 0
            # for payment in payment_ids:
            #     if payment.journal_id.name != 'Customer Advance':
            #         sale_total += payment.amount
            invoice_ids = self.env['account.move'].search([('invoice_origin','=',record.name)]) 
            invoice_received_total = 0.0
            for invoice in invoice_ids:
                invoice_received_total += invoice.amount_total - invoice.amount_residual
            record.amount_received = invoice_received_total

    @api.depends('amount_total','amount_advance','amount_received')
    def _compute_balance(self):
        for record in self:
            record.balance = record.amount_total -  record.amount_received

    def action_confirm(self):
        for order in self:
            mto_route = self.env.ref('stock.route_warehouse0_mto', raise_if_not_found=False)
            mto_lines = order.order_line.filtered(
                lambda l: mto_route in l.product_id.route_ids
            )
            if len(mto_lines) > 1:
                raise ValidationError(
                    _("You cannot confirm this Sale Order because it contains more than one product Kandura Production !!.")
                )
            order.expected_qty = mto_lines.product_uom_qty    
            order.product_state = 'progress'    
        return super(SaleOrder, self).action_confirm()



    def _prepare_invoice(self):
        """Override to ensure narration is set when creating invoice from SO"""
        invoice_vals = super(SaleOrder, self)._prepare_invoice()
        
        # Set default narration if not already present
        if 'narration' not in invoice_vals or not invoice_vals.get('narration'):
            _default_narration = (
                "١. يجب استلام الطلبية خلال ٩٠ يوماً من تاريخها، وإلا سيتم إلغاؤها دون استرجاع العربون.<br/>"
                "٢. الشركة غير مسؤولة عن أي تلف أو تغيير في اللون ناتج عن سوء الاستخدام.<br/>"
                "٣. الفاتورة قابلة للتعديل في اليوم ذاته فقط.<br/>"
                "٤. الملابس الداخلية غير قابلة للاستبدال أو الاسترجاع نهائياً بعد الشراء، وذلك لأسباب صحية ونظافة عامة.<br/>"
                "٥. المنتجات الجاهزة قابلة للاستبدال خلال ٧ أيام من تاريخ الشراء فقط، بشرط أن تكون غير مستخدمة، غير مرتدية، وبحالتهـا الأصلية مع وجود جميع البطاقات والتغليف الأصلي، وتقديم فاتورة الشراء الأصلية.<br/>"
                "٦. لا يُسمح بالاسترجاع النقدي، ويقتصر الاستبدال على المنتجات المتوفرة في المتجر.<br/>"
                "٧. يحق للإدارة رفض أي طلب استبدال في حال عدم الالتزام بالشروط المذكورة أعلاه."
            )    
            invoice_vals['narration'] = _default_narration
        
        return invoice_vals    
    
class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # Make price_subtotal editable by storing it
    price_subtotal = fields.Monetary(
        string="Subtotal",
        compute='_compute_amount',
        store=True,
        readonly=False,  # Make it editable
    )
    price_total = fields.Monetary(
        string="Total",
        compute='_compute_amount',readonly=False,
        store=True, precompute=True)


    @api.onchange('price_subtotal')
    def _onchange_price_subtotal(self):
        """Recalculate unit price when total is changed manually"""
        for line in self:
            if line.product_uom_qty and line.product_uom_qty != 0:
                # Calculate new unit price based on total and quantity
                line.price_unit = line.price_subtotal / line.product_uom_qty

    @api.onchange('price_total')
    def _onchange_price_total(self):
        """Recalculate unit price when total is changed manually"""
        for line in self:
            if line.product_uom_qty and line.product_uom_qty != 0:
                # Calculate new unit price based on total and quantity
                line.price_unit = line.price_total / line.product_uom_qty


    # @api.depends('product_uom_qty', 'discount', 'price_unit', 'tax_id')
    # def _compute_amount(self):
    #     """
    #     Compute the amounts of the SO line.
    #     Override to handle manual total input
    #     """
    #     for line in self:
    #         # Check if price_subtotal was manually set
    #         if not line._origin or line._origin.price_subtotal != line.price_subtotal:
    #             continue
    #         if not line._origin or line._origin.price_total != line.price_total:
    #             continue
    #
    #         # Normal computation
    #         tax_results = self.env['account.tax']._compute_taxes([
    #             line._convert_to_tax_base_line_dict()
    #         ])
    #         totals = list(tax_results['totals'].values())[0]
    #         amount_untaxed = totals['amount_untaxed']
    #         amount_tax = totals['amount_tax']
    #
    #         line.update({
    #             'price_subtotal': amount_untaxed,
    #             'price_tax': amount_tax,
    #             'price_total': amount_untaxed + amount_tax,
    #         })

    @api.onchange('product_uom_qty', 'price_unit', 'discount')
    def _onchange_standard_fields(self):
        """Recalculate total when quantity, price, or discount changes"""
        for line in self:
            if line.product_uom_qty and line.price_unit:
                price = line.price_unit * (1 - (line.discount or 0.0) / 100.0)
                line.price_subtotal = price * line.product_uom_qty
                line.price_total = price * line.product_uom_qty
                
                