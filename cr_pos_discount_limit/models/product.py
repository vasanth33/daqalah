# -*- coding: utf-8 -*-
# Part of Creyox technologies.

from odoo import models, fields, api


class Product(models.Model):
    _inherit = "product.template"

    pd_apply_limit = fields.Boolean()
    product_discount_limit = fields.Char(string="Discount Limit(%)")

    

class ProductProduct(models.Model):
    _inherit = "product.product"

    # pd_apply_limit = fields.Boolean()
    # product_discount_limit = fields.Char(string="Discount Limit(%)")

    @api.model
    def _load_pos_data_fields(self, config_id):
        params = super()._load_pos_data_fields(config_id)
        params += ['product_discount_limit']
        
        return params