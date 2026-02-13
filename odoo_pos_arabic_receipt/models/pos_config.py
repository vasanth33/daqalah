from odoo import api, fields, models, _

class PosConfig(models.Model):
    _inherit = 'pos.config'

    enable_arabic_receipt =  fields.Boolean("Enable Arabic Receipt?", default=True)
    enable_barcode_receipt =  fields.Boolean("Use Barcode code on ticket", default=True)

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    enable_arabic_receipt = fields.Boolean(related='pos_config_id.enable_arabic_receipt', string="Enable Arabic Receipt?", readonly=False)  
    enable_barcode_receipt = fields.Boolean(related='pos_config_id.enable_barcode_receipt', string="Use Barcode code on ticket", readonly=False)  