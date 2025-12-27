# -*- coding: utf-8 -*-

from odoo import models, fields

class StockPicking(models.Model):
    _inherit = 'stock.picking'
    
    state = fields.Selection(
        selection_add=[
            ('in_transit', 'In-Transit'),
        ],
    )
    bill_number_full = fields.Char(string='Bill Number',related='sale_id.bill_number_full')
    
    def make_to_ready(self):
        for record in self:
            record.state = 'assigned'
        return True    
    
