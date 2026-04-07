from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    date_order = fields.Date(
        string='Order Date',
        required=True,
        copy=False,
        default=fields.Date.context_today,
    )
