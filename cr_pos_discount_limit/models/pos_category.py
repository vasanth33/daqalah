# -*- coding: utf-8 -*-
# Part of Creyox technologies.

from odoo import models, fields, api


class POSCategory(models.Model):
    _inherit = "pos.category"

    discount_limit = fields.Char(string="Discount Limit(%)")
    apply_limit = fields.Boolean()

    @api.model
    def _load_pos_data_fields(self, config_id):
        res = super(POSCategory,self)._load_pos_data_fields(config_id)
        res += ["discount_limit"]
        return res