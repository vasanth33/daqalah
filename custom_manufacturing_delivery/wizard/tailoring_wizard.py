from odoo import models, fields, api

class TailoringWizard(models.TransientModel):
    _name = 'tailoring.wizard'
    _description = 'Tailoring Assignment Wizard'
    
    production_id = fields.Many2one('mrp.production', string='Production Order', required=True)
    tailor_id = fields.Many2one('hr.employee', string='Tailor', required=True,domain="[('is_tailor','=',True)]")
    
    def action_assign_tailor(self):
        """Assign tailor to production order and change state to tailoring"""
        self.ensure_one()
        line_id = self.env['manufacturing.finished.line'].sudo().search([('mo_id','=',self.production_id.id)], limit=1)
        if line_id:
            line_id.tailor_id = self.tailor_id.id
            line_id.state = 'tailoring'
        self.production_id.sudo().write({'tailor_id': self.tailor_id.id,'state': 'tailoring','show_produce_all': True})
        self.production_id.sale_id.sudo().write({'product_state': 'tailoring'})
        return {'type': 'ir.actions.act_window_close'}
