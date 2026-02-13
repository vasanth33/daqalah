from odoo import fields, models, api, _, Command

class ResUsers(models.Model):
    _inherit = "res.users"

    name_arabic = fields.Char(string='Arabic Name', required=False)

    @api.model
    def _load_pos_data_fields(self, config_id):
        params = super()._load_pos_data_fields(config_id)
        params += ['name_arabic']
        return params