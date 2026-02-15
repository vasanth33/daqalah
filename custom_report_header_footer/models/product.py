from odoo import models, fields

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    expiration_date = fields.Date()
