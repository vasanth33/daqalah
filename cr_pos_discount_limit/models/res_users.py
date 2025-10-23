# -*- coding: utf-8 -*-
# Part of Creyox technologies.

from odoo import models, fields, api


class ResUsers(models.Model):
    _inherit = "res.users"

    pos_discount_limit = fields.Float(string="Discount Limit(%)")
    is_pos_discount_limit = fields.Boolean(
        string="Do you want to apply pos discount by user?"
    )

    @api.model
    def _load_pos_data_fields(self, config_id):
        res = super(ResUsers,self)._load_pos_data_fields(config_id)
        
        res += ["pos_discount_limit"]
        return res