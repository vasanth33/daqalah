from odoo import models, fields

class PosSession(models.Model):
    _inherit = "pos.session"

    def _loader_params_res_company(self):
        res = super()._loader_params_res_company()
        res["search_params"]["fields"] += [
            "name_arabic" ,"street_arabic", "street2_arabic", "city_arabic", "state_arabic", "zip_arabic", "country_arabic",
            "phone_arabic","email_arabic","vat_arabic","website_arabic",
        ]
        return res
    
    def _loader_params_res_partner(self):
        res = super()._loader_params_res_partner()
        res["search_params"]["fields"] += [
            "name_arabic",
        ]
        return res
    
    def _loader_params_res_users(self):
        res = super()._loader_params_res_users()
        res["search_params"]["fields"] += [
            "name_arabic",
        ]
        return res
    
    def _loader_params_product_product(self):
        res = super()._loader_params_product_product()
        res["search_params"]["fields"] += [
            "name_arabic",
        ]
        return res