from odoo import models, fields, api

class StockPicking(models.Model):
    _inherit = "stock.picking"

    driver_id = fields.Many2one('hr.employee', string="Driver")
    received_by = fields.Char(string="Received By")
    mrp_id = fields.Many2one('mrp.production', string='Manufacturing Order', help='Link to related MO (optional)')
    mrp_checked_by = fields.Many2one('res.users',  string='Checked By')
