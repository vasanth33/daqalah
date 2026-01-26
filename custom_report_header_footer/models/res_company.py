from odoo import models, fields

class ResCompany(models.Model):
    _inherit = 'res.company'

    report_header_image = fields.Binary("Report Header Image")
    report_footer_image = fields.Binary("Report Footer Image")
