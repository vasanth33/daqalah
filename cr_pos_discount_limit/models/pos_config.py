# -*- coding: utf-8 -*-
# Part of Creyox technologies.

from odoo import models, fields, api


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    apply_discount_limit = fields.Selection(
        [
            ("empl", "Users"),
            ("product", "Product"),
            ("product_category", "Product Category"),
        ],
        string="Apply Discount Limit",
        related="pos_config_id.apply_discount_limit",
        readonly=False,
    )

    @api.onchange("apply_discount_limit")
    def _onchange_discount_limit(self):
        products = self.env["product.product"].search([("available_in_pos", "=", True)])
        categories = self.env["pos.category"].search([])
        users = self.env["res.users"].search([])
        if self.apply_discount_limit == "product":
            for product in products:
                product.pd_apply_limit = True
            for category in categories:
                category.apply_limit = False
            for user in users:
                user.is_pos_discount_limit = False
        elif self.apply_discount_limit == "product_category":
            for category in categories:
                category.apply_limit = True
            for product in products:
                product.pd_apply_limit = False
            for user in users:
                user.is_pos_discount_limit = False
        elif self.apply_discount_limit == "empl":
            for product in products:
                product.pd_apply_limit = False
            for category in categories:
                category.apply_limit = False
            for user in users:
                user.is_pos_discount_limit = True


class POSConfig(models.Model):
    _inherit = "pos.config"

    apply_discount_limit = fields.Selection(
        [
            ("empl", "Users"),
            ("product", "Product"),
            ("product_category", "Product Category"),
        ],
        string="Apply Discount Limit",
    )
