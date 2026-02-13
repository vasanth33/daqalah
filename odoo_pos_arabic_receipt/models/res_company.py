from odoo import fields, models, api, _, Command

class ResCompany(models.Model):
    _inherit = "res.company"

    name_arabic = fields.Char(string='Company Name', required=False)
    street_arabic = fields.Char(string='Street')
    street2_arabic = fields.Char(string='Street2')
    city_arabic = fields.Char(string='City')
    state_arabic = fields.Char(string='State')
    zip_arabic = fields.Char(string='Zip')
    country_arabic = fields.Char(string='Zip')
    phone_arabic = fields.Char(string='Phone')
    vat_arabic = fields.Char(string='Tax ID')
    email_arabic = fields.Char(string='Email')
    website_arabic = fields.Char(string='Website')

    @api.model
    def _load_pos_data_fields(self, config_id):
        params = super()._load_pos_data_fields(config_id)
        params += [
            "name_arabic" ,"street_arabic", "street2_arabic", "city_arabic", "state_arabic", "zip_arabic", "country_arabic",
            "phone_arabic","email_arabic","vat_arabic","website_arabic",
        ]
        return params

    