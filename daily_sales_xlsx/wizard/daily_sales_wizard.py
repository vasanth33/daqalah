from odoo import api, fields, models
import io
import xlsxwriter
import base64
from datetime import date
from datetime import datetime


class DailySalesWizard(models.TransientModel):
    _name = "daily.sales.wizard"
    _description = "Daily Sales XLSX Wizard"

    date = fields.Date(string='Report Date', required=True, default=fields.Date.context_today)
    file_data = fields.Binary('Excel Report', readonly=True)
    file_name = fields.Char('File Name', readonly=True)

    def action_generate_excel(self):
        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer)
        sheet = workbook.add_worksheet('Daily Sales Report')
        header_format = workbook.add_format({
            'bold': True,
            'align': 'center',
            'valign': 'vcenter',
            'bg_color': '#B4B7D1',  # Light grey
            'border': 1  # Optional: adds border
        })
        yellow_format = workbook.add_format({
            'bold': True,
            'align': 'center',
            'valign': 'vcenter',
            'bg_color': '#FFFF00',  # Yellow
            'border': 1
        })  
        title_format = workbook.add_format({
            'bold': True,
            'align': 'center',
            'valign': 'vcenter',
            'bg_color': '#D3D3D3',
            'font_size': 14
        })              
        date_str = self.date.strftime('%d-%m-%y')
        row = 0
        sheet.merge_range(row, 1, row, 7, f'Daily Report for {date_str}', title_format)
        row += 2
        ######## POS Section #########
        sheet.write(row, 1, 'POS', yellow_format)
        row += 2
        # Get POS payments for the date
        pos_orders = self.env['pos.order'].search([
            ('date_order', '>=', f'{self.date} 00:00:00'),
            ('date_order', '<=', f'{self.date} 23:59:59'),
            ('state', '!=', 'draft')
        ])
        payments = {}
        pos_line_data = []
        sn = 1
        total_amt = 0
        cash_total = 0.0
        card_total = 0.0
        for order in pos_orders:
            payment_ids = self.env['pos.payment'].search([('pos_order_id', '=', order.id)])
            for payment in payment_ids:
                if payment.payment_method_line_id.name == 'Cash':
                    cash_total += payment.amount
                else:
                    card_total += payment.amount    
                if len(order.lines.mapped('sale_order_origin_id')) == 0:
                    pos_line_data.append([
                        sn,
                        order.pos_reference or order.name,
                        order.partner_id.name or '',
                        payment.amount,
                        payment.amount,
                        payment.payment_method_line_id.name if payment else '',
                        order.amount_total - order.amount_paid
                    ])
                    sn += 1
                    total_amt += order.amount_total
        for k, v in payments.items():
            sheet.write(row, 1, str(k).capitalize())
            sheet.write(row, 2, v)
            total_amt += v
            row += 1
        sheet.write(row, 1, 'TOTAL', header_format)
        sheet.write(row, 2, total_amt, title_format)
        row += 2
        # Table header
        headers = ['S.No', 'Bill No', 'Customer Name','Total Sales Amount', 'Total Collection Amount',  'Mode of Payment', 'Balance']
        for i, h in enumerate(headers):
            sheet.write(row, i + 1, h, header_format)
        row += 1
        # Table data
        pos_total = 0
        adv_total = 0
        for l in pos_line_data:
            for i, val in enumerate(l):
                sheet.write(row, i + 1, val)
            pos_total += l[3]
            adv_total += l[4]
            row += 1
        sheet.write(row, 3, 'TOTAL', header_format)
        sheet.write(row, 4, pos_total, title_format)
        sheet.write(row, 5, pos_total, title_format)
        sheet.write(row, 6, adv_total, title_format)
        sheet.write(row, 7, 0, title_format)
        row += 3

        ######## SALES Section #########
        sheet.write(row, 1, 'SALES ORDER', yellow_format)
        row += 2
        
        # First, search for payments on the selected date
        payment_ids = self.env['account.payment'].search([
            ('date', '=', self.date),
            ('state', 'in', ['paid','in_process']),
        ])
        
        sales_lines = []
        salepayments = {}
        sn = 1
        sale_total = 0
        processed_sale_orders = set()  # Track which sale orders we've already processed
        
        # Process payments found on this date
        for payment in payment_ids:
            # if payment.journal_id.name != 'Customer Advance':
            sale_amount = 0.0
            sale_order = None
            
            # Calculate totals based on payment method
            if payment.payment_method_line_id.name == 'Cash':
                if payment.payment_type == 'outbound':
                    cash_total -= payment.amount
                    sale_total -= payment.amount
                else:
                    cash_total += payment.amount
                    sale_total += payment.amount
            else:
                if payment.payment_type == 'outbound':
                    card_total -= payment.amount
                    sale_total -= payment.amount
                else:
                    card_total += payment.amount
                    sale_total += payment.amount
            
            # Get sale order from invoice
            if payment.reconciled_invoice_ids:
                if payment.reconciled_invoice_ids[0].invoice_origin:
                    sale_order = self.env['sale.order'].search([
                        ('name', '=', payment.reconciled_invoice_ids[0].invoice_origin)
                    ], limit=1)
                    if sale_order:
                        sale_amount = sale_order.amount_total
                        processed_sale_orders.add(sale_order.id)
            
            # Calculate balance amount
            balance_amount = 0.0
            for inv in payment.reconciled_invoice_ids:
                balance_amount += inv.amount_residual
            
            sales_lines.append([
                sn,
                payment.name,
                payment.partner_id.name or '',
                sale_amount,
                -payment.amount if payment.payment_type == 'outbound' else payment.amount,
                payment.payment_method_line_id.name if payment.payment_method_line_id else '',
                balance_amount
            ])
            sn += 1
        
        # Now fetch delivery orders with delivered_date on the selected date
        delivery_orders = self.env['stock.picking'].search([
            ('delivered_date', '=', self.date),
            ('delivered_date', '!=', False),
            ('picking_type_code', '=', 'outgoing'),  # Only delivery orders
            ('state', '=', 'done')  # Only completed deliveries
        ])
        
        # Process delivery orders that haven't been processed yet (no payment found)
        for delivery in delivery_orders:
            sale_order = delivery.sale_id
            
            if not sale_order:
                continue
            
            # Skip if we already processed this sale order (has payment)
            if sale_order.id in processed_sale_orders:
                continue
            
            # This delivery order has no payment, so add with 0 payment amount
            sales_lines.append([
                sn,
                sale_order.name,
                sale_order.partner_id.name or '',
                sale_order.amount_total,
                0.0,  # No payment amount
                '',  # No payment method
                sale_order.amount_total  # Full balance (unpaid)
            ])
            sn += 1
            processed_sale_orders.add(sale_order.id)
        
        # Payment summary by mode
        for k, v in salepayments.items():
            sheet.write(row, 1, str(k).capitalize())
            sheet.write(row, 2, v)
            sale_total += v
            row += 1
        sheet.write(row, 1, 'TOTAL', header_format)
        sheet.write(row, 2, sale_total, title_format)
        row += 2
        for i, h in enumerate(headers):
            sheet.write(row, i + 1, h, header_format)
        row += 1
        sale_total_full, sale_adv, sale_bal = 0, 0, 0
        for l in sales_lines:
            for i, val in enumerate(l):
                sheet.write(row, i + 1, val)
            sale_total_full += l[3]
            sale_adv += l[4]
            sale_bal += l[6]
            row += 1
        sheet.write(row, 3, 'TOTAL', header_format)
        sheet.write(row, 4, sale_total_full, title_format)
        sheet.write(row, 5, sale_adv, title_format)
        sheet.write(row, 7, sale_bal, title_format)
        row += 3


        grand_sale_total = sale_total_full + pos_total
        sheet.write(row, 3, 'GRAND SALES', header_format)
        sheet.write(row, 4, grand_sale_total, title_format)
        row += 3   
######## ACCOUNT PAYMENTS #######
        sheet.write(row, 1, 'ADVANCE PAYMENTS', yellow_format)
        row += 2
        accpayments = {}
        acc_lines = []
        sn = 1
        payments_acc = self.env['account.payment'].search([
            ('date', '=', self.date),
            ('payment_type', '=', 'inbound')
        ])
        acc_total = 0
        for p in payments_acc:
            if p.amount > 0:
                if p.journal_id.name == 'Customer Advance':
                    if p.payment_method_line_id.name == 'Cash':
                        cash_total += p.amount
                    else:
                        card_total += p.amount    
                    accpayments.setdefault(p.journal_id.type, 0)
                    accpayments[p.journal_id.type] += p.amount
                    acc_lines.append([
                        sn, p.name, p.partner_id.name, p.amount, p.payment_method_line_id.name
                    ])
                    acc_total += p.amount
                    sn += 1
        for k, v in accpayments.items():
            sheet.write(row, 1, str(k).capitalize())
            sheet.write(row, 2, v)
        row += 1
        sheet.write(row, 1, 'TOTAL', header_format)
        sheet.write(row, 2, acc_total, title_format)
        row += 2
        acc_headers = ['S.No', 'Bill No', 'Customer Name', 'Total Amount', 'Mode of Payment']
        for i, h in enumerate(acc_headers):
            sheet.write(row, i + 1, h, header_format)
        row += 1
        for l in acc_lines:
            for i, val in enumerate(l):
                sheet.write(row, i + 1, val)
            row += 1
        sheet.write(row, 3, 'TOTAL', header_format)
        sheet.write(row, 4, acc_total, title_format)
        row += 3

        ######## GRAND TOTAL ###########
        
        sheet.write(row+1, 2, 'TOTAL CASH COLLECTION', header_format)
        sheet.write(row+1, 3, cash_total, title_format)

        sheet.write(row+2, 2, 'TOTAL VISA COLLECTION', header_format)
        sheet.write(row+2, 3, card_total, title_format)

        sheet.write(row+4, 2, 'GRAND TOTAL', header_format)
        sheet.write(row+4, 3, cash_total + card_total, title_format)

        all_rows = []
        
        # Add headers for POS section
        all_rows.append(headers)
        all_rows.extend(pos_line_data)
        
        # Add headers and data for SALES section
        all_rows.append(headers)
        all_rows.extend(sales_lines)
        
        # Add headers and data for ACCOUNT PAYMENTS section
        all_rows.append(acc_headers)
        all_rows.extend(acc_lines)
        
        # Compute max width for each column
        col_widths = {}
        for row_data in all_rows:
            for idx, val in enumerate(row_data):
                text_length = len(str(val)) if val is not None else 0
                if idx not in col_widths:
                    col_widths[idx] = text_length
                else:
                    col_widths[idx] = max(col_widths[idx], text_length)
        
        # Set column widths with padding
        for col_idx, width in col_widths.items():
            sheet.set_column(col_idx + 1, col_idx + 1, width + 2)  # +1 since you start at col 1
        max_width_b = 20
        sheet.set_column(1, 1, max_width_b + 2)
        workbook.close()
        buffer.seek(0)
        file_data = base64.b64encode(buffer.read())
        self.file_data = file_data
        self.file_name = f'Daily-Sales-Report-{date_str}.xlsx'
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{self._name}/{self.id}/file_data/{self.file_name}?download=true',
            'target': 'new',
        }

