from odoo import fields, models, api, _, Command

class ProductProduct(models.Model):
    _inherit = "product.product"

    name_arabic = fields.Char(string='Product Name (Arabic)', required=False)
    
    @api.model
    def _load_pos_data_fields(self, config_id):
        params = super()._load_pos_data_fields(config_id)
        params += ['name_arabic']
        return params