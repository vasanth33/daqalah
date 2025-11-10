# -*- coding: utf-8 -*-
from odoo import models, fields, api, tools
from odoo.exceptions import UserError
from datetime import datetime, timedelta


class POSSalespersonReport(models.Model):
    _name = 'report.pos.salesperson'
    _description = 'POS Salesperson Sales Report'
    _auto = False
    _order = 'date desc, salesperson_id'

    date = fields.Date(string='Date', readonly=True)
    salesperson_id = fields.Many2one('res.users', string='Salesperson', readonly=True)
    session_id = fields.Many2one('pos.session', string='Session', readonly=True)
    order_count = fields.Integer(string='Orders', readonly=True)
    total_sales = fields.Float(string='Total Sales', readonly=True)
    payment_bank = fields.Float(string='Bank Payment', readonly=True)
    payment_cash = fields.Float(string='Cash Payment', readonly=True)


class PosSalespersonReportWizard(models.TransientModel):
    _name = 'pos.salesperson.report.wizard'
    _description = 'POS Salesperson Report Wizard'

    date_from = fields.Date(string="Date From")
    date_to = fields.Date(string="Date To")
    date = fields.Date(equired=True)
    salesperson_ids = fields.Many2many(
        'res.users',
        string="Salespersons",
        help="Select one or more salespersons to include in the report."
    )

    
    def _get_report_data(self):
        report_data = {}
    
        pos_order_total = 0.0
        sales_order_total = 0.0
        pos_orders = self.env['pos.order'].search([
            ('date_order', '>=', f'{self.date} 00:00:00'),
            ('date_order', '<=', f'{self.date} 23:59:59'),
            ('state', '!=', 'draft')
        ])
        sn = 1
        total_amt = 0
        cash_total = 0.0
        card_total = 0.0
        for order in pos_orders:
            payment_id = self.env['pos.payment'].search([('pos_order_id', '=', order.id)], limit=1)
            if payment_id.payment_method_id.name == 'Cash':
                cash_total += order.amount_paid
                pos_order_total += order.amount_paid  
            else:
                card_total += order.amount_paid    
                pos_order_total += order.amount_paid 
        payment_ids = self.env['account.payment'].search([
            ('date', '>=', f'{self.date} 00:00:00'),
            ('date', '<=', f'{self.date} 23:59:59'),
        ])
        sn = 1
        sale_total = 0
        for payment in payment_ids:
            if payment.journal_id.name != 'Customer Advance':
                sale_amount = 0.0
                if payment.payment_method_id.name == 'Cash':
                    if payment.payment_type == 'outbound':
                        cash_total -= payment.amount
                        sale_total -= payment.amount
                        sales_order_total -= payment.amount
                    else:
                        cash_total += payment.amount
                        sale_total += payment.amount
                        sales_order_total += payment.amount
                else:
                    if payment.payment_type == 'outbound':
                        card_total -= payment.amount
                        sale_total -= payment.amount
                        sales_order_total -= payment.amount
                    else:
                        card_total += payment.amount   
                        sale_total += payment.amount   
                        sales_order_total += payment.amount  
            sales_persons =  pos_orders.mapped('user_id')    
            salesperson_data = []
            for sp in sales_persons:
                sp_pos_orders = self.env['pos.order'].search([
                                ('date_order', '>=', f'{self.date} 00:00:00'),
                                ('date_order', '<=', f'{self.date} 23:59:59'),
                                ('state', '!=', 'draft'),('user_id','=',sp.id)
                                ])      
                sp_total = 0
                for order in sp_pos_orders:
                    sp_total += order.amount_paid
                    
                salesperson_data.append({
                'salesperson': sp.name,
                'total_sales': sp_total,
                })
        report_data = {
            'date':self.date.strftime("%Y-%m-%d"),
            'pos_total': pos_order_total,
            'sale_total': sales_order_total,
            'payment_bank': cash_total,
            'payment_cash': card_total,
            'pos_records': salesperson_data,
        }
        return report_data

    def action_print_report(self):
        return self.env.ref('pos_salesperson_report.action_report_pos_salesperson_pdf').report_action(self)
