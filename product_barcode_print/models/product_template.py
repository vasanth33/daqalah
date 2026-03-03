# -*- coding: utf-8 -*-
from odoo import models, fields, api
import base64
import io


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    custom_barcode = fields.Char(
        string='Barcode',
        copy=False,
        index=True,
        help='Enter the product barcode (EAN, UPC, Code128, etc.)',
    )

    custom_barcode_image = fields.Char(
        string='Barcode Image Base64',
        compute='_compute_barcode_image',
        store=False,
    )

    @api.depends('custom_barcode')
    def _compute_barcode_image(self):
        for rec in self:
            if rec.custom_barcode:
                try:
                    from barcode import Code128
                    from barcode.writer import ImageWriter

                    buffer = io.BytesIO()
                    options = {
                        'module_width': 0.4,
                        'module_height': 8.0,
                        'quiet_zone': 1.0,
                        'font_size': 0,
                        'text_distance': 0,
                        'background': 'white',
                        'foreground': 'black',
                        'write_text': False,
                    }
                    code = Code128(rec.custom_barcode, writer=ImageWriter())
                    code.write(buffer, options=options)
                    buffer.seek(0)
                    rec.custom_barcode_image = base64.b64encode(buffer.read()).decode('utf-8')
                except Exception:
                    rec.custom_barcode_image = False
            else:
                rec.custom_barcode_image = False

    def action_print_barcode(self):
        if not self.custom_barcode:
            raise models.ValidationError(
                'Please set a Barcode on this product before printing.'
            )
        return self.env.ref(
            'product_barcode_print.action_report_product_barcode'
        ).report_action(self)