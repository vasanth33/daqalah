from odoo import models, fields, api,_
from odoo.exceptions import UserError,ValidationError
import uuid
import random
import string
from django.template.defaultfilters import default

class ResPartner(models.Model):
    """inherited partner"""
    _inherit = "res.partner"
    _rec_names_search = ['name','phone','mobile']
    
    
    bill_number = fields.Char(
        string="Bill Number",
        search='_search_bill_number',
        store=False
    )

    advance_payment_count = fields.Integer(
        "Number of Advance Payments Generated",
        compute='_compute_advance_payment_count')

    @api.model
    def _search_bill_number(self, operator, value):
        # Find all Sale Orders with matching bill number
        sale_orders = self.env['sale.order'].search([('bill_number_full', operator, value)])
        partner_ids = sale_orders.mapped('partner_id').ids
        return [('id', 'in', partner_ids)]

    @api.depends('is_company')
    def _compute_company_type(self):
        for partner in self:
            partner.company_type = 'person'

    def _compute_advance_payment_count(self):
        self.advance_payment_count = 0
        payments = []
        for record in self:
            journal_id = self.env['account.journal'].search([('name','=','Customer Advance')],limit=1)
            if journal_id:
                payments = self.env['account.payment'].search([('partner_id','=',record.id),('journal_id','=',journal_id.id)])
            record.advance_payment_count = len(payments)

    @api.constrains('phone', 'mobile')
    def _check_duplicate_phone_mobile(self):
        for partner in self:
            number = partner.phone or partner.mobile
            if not number:
                continue
            duplicate = self.search([
                ('id', '!=', partner.id),
                '|',
                ('phone', '=', number),
                ('mobile', '=', number),
                ('company_id', '=', partner.company_id.id),
                ('active', '=', True),
            ], limit=1)
            if duplicate:
                raise ValidationError(_("A customer already exists with this phone number:\n%s") % duplicate.display_name)
                

class ManufacturingFinishedLine(models.Model):
    _name = 'manufacturing.finished.line'
    _description = 'Finished Products'
    _order = 'id DESC'

    name = fields.Char(string="Name", required=True)
    mo_id = fields.Many2one('mrp.production', string="Manufacturing Order")
    sale_order_id = fields.Many2one('sale.order', string="Sale Order")
    product_id = fields.Many2one('product.product', string="Product")
    barcode = fields.Char(string="Barcode", readonly=True)
    state = fields.Selection([
        ('stitching', 'Stitching'),
        ('ready_to_dispatch', 'Ready To Dispatch'),
        ('in_transit', 'In Transit'),
        ('in_store', 'In Store'),
        ('delivered', 'Delivered')
    ], string="State", default='stitching')
    tailor_id = fields.Many2one('hr.employee',domain="[('is_tailor','=',True)]")
    quantity = fields.Integer(default=1)
    date = fields.Date()
    bill_number = fields.Char(related='sale_order_id.bill_number_full')
    

    def action_mark_in_transit(self):
        for line in self:
            line.state = 'in_transit'

    def action_mark_in_store(self):
        for line in self:
            line.state = 'in_store'

    def action_mark_delivered(self):
        for line in self:
            line.state = 'delivered'

    def update_state_from_picking(self, picking):
        for line in self:
            if picking.location_dest_id.usage == 'internal' and picking.location_id.usage == 'internal':
                line.state = 'in_store'
            if picking.location_dest_id.usage == 'internal' and picking.location_id.usage == 'transit':
                line.state = 'in_store'
            elif picking.location_id.usage == 'internal' and picking.location_dest_id.usage == 'customer':
                # Store to customer
                line.state = 'delivered'
                line.product_id.active = False
            elif picking.location_id.usage == 'production' and picking.location_dest_id.usage == 'internal':
                # Optional: factory out to internal → in_transit
                line.state = 'in_transit'
            elif picking.location_dest_id.usage == 'transit' and picking.location_id.usage == 'internal':
                # Factory to store (internal move)
                line.state = 'in_transit'

    
