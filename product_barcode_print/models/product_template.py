# -*- coding: utf-8 -*-
from odoo import models, fields, api,_
from odoo.exceptions import ValidationError,UserError
import base64
import io
import logging
from barcode import Code128
from barcode.writer import ImageWriter
import random

_logger = logging.getLogger(__name__)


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

    def _generate_unique_code(self):
        while True:
            code = str(random.randint(10000000, 99999999))
            exists = self.search([('custom_barcode', '=', code)], limit=1)
            if not exists:
                return code

    @api.model
    def create(self, vals):
        if not self.env.user.has_group('base.group_system'):
            raise UserError(_(
                'You do not have permission to create products. '
                'Please contact your administrator.'
            ))            
        if not vals.get('custom_barcode'):
            vals['custom_barcode'] = self._generate_unique_code()
        return super().create(vals)

    def wrire(self, vals):
        if not self.env.user.has_group('base.group_system'):
            raise UserError(_(
                'You do not have permission to modify products. '
                'Please contact your administrator.'
            ))        
        if not vals.get('custom_barcode'):
            vals['custom_barcode'] = self._generate_unique_code()
        return super().create(vals)

    def unlink(self):
        if not self.env.user.has_group('base.group_system'):
            raise UserError(_(
                'You do not have permission to delete products. '
                'Please contact your administrator.'
            ))
        return super().unlink()
    
    @api.depends('custom_barcode')
    def _compute_barcode_image(self):
        for rec in self:
            if rec.custom_barcode:
                try:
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
                except Exception as e:
                    _logger.error("Failed to generate barcode for %s: %s", rec.custom_barcode, e)
                    rec.custom_barcode_image = False
            else:
                rec.custom_barcode_image = False

    def action_print_barcode(self):
        """Print barcode for a single product (form view smart button)."""
        if not self.custom_barcode:
            raise ValidationError(
                'Please set a Barcode on this product before printing.'
            )
        return self.env.ref(
            'product_barcode_print.action_report_product_barcode'
        ).report_action(self)

    def action_print_barcode_multi(self):
        """Print barcodes for multiple selected products (list view action)."""
        records_with_barcode = self.filtered(lambda r: r.custom_barcode)
        if not records_with_barcode:
            raise ValidationError(
                'None of the selected products have a Barcode set. '
                'Please set a Barcode on at least one product before printing.'
            )
        return self.env.ref(
            'product_barcode_print.action_report_product_barcode'
        ).report_action(records_with_barcode)

class ProductProduct(models.Model):
    _inherit = 'product.product'

    def write(self, vals):
        if not self.env.user.has_group('base.group_system'):
            raise UserError(_(
                'You do not have permission to modify product variants. '
                'Please contact your administrator.'
            ))
        return super().write(vals)

    @api.model
    def create(self, vals):
        if not self.env.user.has_group('base.group_system'):
            raise UserError(_(
                'You do not have permission to create product variants. '
                'Please contact your administrator.'
            ))
        return super().create(vals)

    def unlink(self):
        if not self.env.user.has_group('base.group_system'):
            raise UserError(_(
                'You do not have permission to delete product variants. '
                'Please contact your administrator.'
            ))
        return super().unlink()

