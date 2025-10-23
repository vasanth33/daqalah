# -- coding: utf-8 --
# Part of Creyox Technologies


from odoo import models, fields


class PosSession(models.Model):
    _inherit = "pos.session"

    def _loader_params_product_product(self):
        result = super()._loader_params_product_product()
        result["search_params"]["fields"].extend(
            [
                "product_discount_limit",
            ]
        )
        return result

    def _loader_params_pos_category(self):
        result = super()._loader_params_pos_category()
        result["search_params"]["fields"].extend(
            [
                "discount_limit",
            ]
        )
        return result

    def _loader_params_res_users(self):
        result = super()._loader_params_res_users()
        result["search_params"]["fields"].extend(
            [
                "pos_discount_limit",
            ]
        )
        return result
