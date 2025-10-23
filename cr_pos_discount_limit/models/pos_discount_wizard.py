from odoo import models, fields, api

class POSDiscountWizard(models.TransientModel):
    _name = 'pos.discount.wizard'
    _description = 'POS Discount Report Wizard'

    start_date = fields.Datetime('Start Date', required=True)
    end_date = fields.Datetime('End Date', required=True)

    def print_report(self):
        lines = self.env['pos.order.line'].sudo().search([
            ('create_date', '>=', self.start_date),
            ('create_date', '<=', self.end_date),
            ('discount_amount', '>', 0),
        ])
        report = self.env['ir.actions.report']._get_report_from_name(
            'cr_pos_discount_limit.report_pos_discount_document'
        )
        return report.report_action(
            lines,
            data={'start_date': self.start_date, 'end_date': self.end_date}
        )
  
class ReportPosDiscount(models.AbstractModel):
    _name = 'report.cr_pos_discount_limit.report_pos_discount_document'
    _description = 'POS Discount Report'
    
    @api.model
    def _get_report_values(self, docids, data=None):
        # Fetch all pos.order.line records with discount_amount > 0
        lines = self.env['pos.order.line'].search([
            ('discount_amount', '>', 0)
        ], order='create_date desc')
        
        return {
            'doc_ids': docids,
            'doc_model': 'pos.order.line',
            'docs': lines,
            'data': data,
        }
                