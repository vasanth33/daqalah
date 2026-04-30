from odoo import models, fields


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    # ── Identity ──────────────────────────────────────────────────────────────
    name = fields.Char(tracking=True)
    description = fields.Html(tracking=True)
    description_picking = fields.Html(tracking=True)
    description_pickingout = fields.Html(tracking=True)
    description_pickingin = fields.Html(tracking=True)
    description_purchase = fields.Html(tracking=True)
    description_sale = fields.Html(tracking=True)
    type = fields.Selection(tracking=True)
    categ_id = fields.Many2one(tracking=True)
    sale_ok = fields.Boolean(tracking=True)
    purchase_ok = fields.Boolean(tracking=True)
    active = fields.Boolean(tracking=True)
    list_price = fields.Float(tracking=True)          # Sales Price
    standard_price = fields.Float(tracking=True)      # Cost
    currency_id = fields.Many2one(tracking=True)
    cost_currency_id = fields.Many2one(tracking=True)
    property_account_income_id = fields.Many2one(tracking=True)
    property_account_expense_id = fields.Many2one(tracking=True)
    uom_id = fields.Many2one(tracking=True)
    uom_po_id = fields.Many2one(tracking=True)
    default_code = fields.Char(tracking=True)
    barcode = fields.Char(tracking=True)
    custom_barcode = fields.Char(tracking=True)
    responsible_id = fields.Many2one(tracking=True)
    weight = fields.Float(tracking=True)
    volume = fields.Float(tracking=True)
    sale_delay = fields.Float(tracking=True)           # Customer Lead Time
    purchase_delay = fields.Float(tracking=True)       # Vendor Lead Time (days_to_purchase)
    produce_delay = fields.Float(tracking=True)        # Manufacturing Lead Time
    tracking = fields.Selection(tracking=True)         # None / By Lot / By SN
    purchase_method = fields.Selection(tracking=True)  # received qty / ordered qty
    invoice_policy = fields.Selection(tracking=True)   # ordered / delivered
    company_id = fields.Many2one(tracking=True)
