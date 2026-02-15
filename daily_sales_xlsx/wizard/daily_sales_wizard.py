from odoo import api, fields, models
import io
import xlsxwriter
import base64
from datetime import date
from datetime import datetime
import logging
_logger = logging.getLogger(__name__)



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
        total_format = workbook.add_format({
            'bold': True,
            'align': 'right',
            'valign': 'vcenter',
            'bg_color': '#D3D3D3',
            'font_size': 14
        })

        date_str = self.date.strftime('%d-%m-%y')
        row = 0
        sheet.merge_range(row, 1, row, 7, f'Daily Report for {date_str}', title_format)
        row += 2
        ######## POS Section #########
        sheet.merge_range(row, 1, row, 5, 'POS', yellow_format)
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
                if payment.payment_method_id.name == 'Cash':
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
                        payment.payment_method_id.name if payment else '',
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
        sheet.write(row, 2, total_amt, total_format)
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
        sheet.write(row, 4, pos_total, total_format)
        sheet.write(row, 5, pos_total, total_format)
        sheet.write(row, 7, 0, total_format)
        row += 3

        ######## SALES Section #########
        sheet.merge_range(row, 1, row, 5, 'SALES ORDER', yellow_format)
        row += 2

        sales_lines = []
        salepayments = {}
        sn = 1
        sale_total = 0
        processed_sale_orders = set()  # Track which sale orders we've already processed

        # First, fetch delivery orders with delivered_date on the selected date
        delivery_orders = self.env['stock.picking'].search([
            ('delivered_date', '=', self.date),
            ('delivered_date', '!=', False),
            ('picking_type_code', '=', 'outgoing'),  # Only delivery orders
            ('state', '=', 'done')  # Only completed deliveries
        ])
        _logger.info('Delivery Orders: %s' % (delivery_orders))
        # Process delivery orders
        for delivery in delivery_orders:
            sale_order = delivery.sale_id

            if not sale_order:
                continue

            # Mark this sale order as processed
            processed_sale_orders.add(sale_order.id)

            # Get all payments for this sale order
            invoice_ids = self.env['account.move'].search([
                ('invoice_origin', '=', sale_order.name),
                ('move_type', '=', 'out_invoice')
            ])

            total_payment_before_delivery = 0.0
            payment_on_delivery_date = 0.0
            payment_method = ''
            delivery_date = delivery.delivered_date

            # Get all payments related to this sale order
            for invoice in invoice_ids:
                payment_ids = self.env['account.payment'].search([
                    ('reconciled_invoice_ids', 'in', invoice.ids),
                    ('state', 'in', ['posted', 'reconciled', 'paid', 'in_process'])
                ])
                for payment in payment_ids:
                    payment_date = payment.date
                    _logger.info('Payment Date: %s' % (payment_date))
                    _logger.info('Payment Collected: %s' % (delivery_date))
                    
                    # Check if payment was made before delivery date
                    if payment_date < delivery_date:
                        if payment.payment_type == 'inbound':
                            total_payment_before_delivery += payment.amount
                        else:
                            total_payment_before_delivery -= payment.amount
                    
                    # Check if payment was made on delivery date
                    elif payment_date == delivery_date:
                        if payment.payment_type == 'inbound':
                            payment_on_delivery_date += payment.amount
                        else:
                            payment_on_delivery_date -= payment.amount
                        
                        # Get payment method from the payment on delivery date
                        if payment.payment_method_line_id:
                            payment_method = payment.payment_method_line_id.name
            _logger.info('Payment Collected: %s' % (total_payment_before_delivery))  
            # Calculate collection amount
            collection_amount = 0.0
            
            # If sale order amount equals total payment before delivery, it's advance payment
            # So collection amount on delivery date is 0
            if abs(sale_order.amount_total - total_payment_before_delivery) < 0.01:  # Small tolerance for float comparison
                collection_amount = 0.0
            else:
                # Otherwise, collection amount is the payment made on delivery date
                collection_amount = payment_on_delivery_date

            # Update cash/card totals based on collection
            if collection_amount > 0:
                if payment_method == 'Cash':
                    cash_total += collection_amount
                else:
                    card_total += collection_amount

            # Calculate balance amount
            total_paid = total_payment_before_delivery + payment_on_delivery_date
            balance_amount = sale_order.amount_total - total_paid

            # Add to sales lines
            sales_lines.append([
                sn,
                sale_order.name,
                sale_order.partner_id.name or '',
                sale_order.amount_total,
                collection_amount,  # Collection amount (0 if advance payment)
                payment_method,
                balance_amount
            ])
            _logger.info('Sale Amount: %s' % (sale_order.amount_total))
            _logger.info('Collection Amount: %s' % (collection_amount))
            _logger.info('Balance Amount: %s' % (balance_amount))
            sn += 1
            sale_total += collection_amount

        # Now process payments on the selected date that are NOT linked to delivery orders
        payment_ids = self.env['account.payment'].search([
            ('date', '=', self.date),
            ('state', 'in', ['paid', 'in_process', 'posted', 'reconciled']),
            ('payment_type', 'in', ['inbound', 'outbound'])
        ])

        for payment in payment_ids:
            # Skip if it's a customer advance payment (will be handled in advance section)
            if payment.journal_id.name == 'Customer Advance':
                continue

            sale_amount = 0.0
            sale_order = None

            # Get sale order from invoice
            if payment.reconciled_invoice_ids:
                if payment.reconciled_invoice_ids[0].invoice_origin:
                    sale_order = self.env['sale.order'].search([
                        ('name', '=', payment.reconciled_invoice_ids[0].invoice_origin)
                    ], limit=1)
                    
                    if sale_order:
                        # Skip if this sale order was already processed via delivery
                        if sale_order.id in processed_sale_orders:
                            continue
                        
                        sale_amount = sale_order.amount_total
                        processed_sale_orders.add(sale_order.id)

            # If no sale order found, this might be a direct payment
            if not sale_order:
                continue

            # Calculate totals based on payment method
            payment_amount = payment.amount if payment.payment_type == 'inbound' else -payment.amount
            
            if payment.payment_method_line_id.name == 'Cash':
                cash_total += payment_amount
            else:
                card_total += payment_amount

            # Calculate balance amount
            balance_amount = 0.0
            for inv in payment.reconciled_invoice_ids:
                balance_amount += inv.amount_residual

            sales_lines.append([
                sn,
                sale_order.name if sale_order else payment.name,
                payment.partner_id.name or '',
                sale_amount,
                payment_amount,
                payment.payment_method_line_id.name if payment.payment_method_line_id else '',
                balance_amount
            ])
            sn += 1
            sale_total += payment_amount

        # Payment summary by mode
        for k, v in salepayments.items():
            sheet.write(row, 1, str(k).capitalize())
            sheet.write(row, 2, v)
            row += 1
        sheet.write(row, 1, 'TOTAL', header_format)
        sheet.write(row, 2, sale_total, total_format)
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
        sheet.write(row, 4, sale_total_full, total_format)
        sheet.write(row, 5, sale_adv, total_format)
        sheet.write(row, 7, sale_bal, total_format)
        row += 3


        grand_sale_total = sale_total_full + pos_total
        sheet.write(row, 3, 'GRAND SALES', header_format)
        sheet.write(row, 4, grand_sale_total, total_format)
        row += 3
        
        ######## ACCOUNT PAYMENTS #######
        sheet.merge_range(row, 1, row, 5, 'ADVANCE PAYMENTS', yellow_format)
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
                    accpayments.setdefault(p.payment_method_line_id.name, 0)
                    accpayments[p.payment_method_line_id.name] += p.amount
                    acc_lines.append([
                        sn, p.name, p.partner_id.name, p.amount, p.payment_method_line_id.name
                    ])
                    acc_total += p.amount
                    sn += 1
        for k, v in accpayments.items():
            sheet.write(row, 1, str(k).capitalize())
            sheet.write(row, 2, v)
            row += 1
        row += 2
        sheet.write(row, 1, 'TOTAL', header_format)
        sheet.write(row, 2, acc_total, total_format)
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
        sheet.write(row, 4, acc_total, total_format)
        row += 3

        ######## GRAND TOTAL ###########

        sheet.write(row+1, 2, 'TOTAL CASH COLLECTION', header_format)
        sheet.write(row+1, 3, cash_total, total_format)

        sheet.write(row+2, 2, 'TOTAL VISA COLLECTION', header_format)
        sheet.write(row+2, 3, card_total, total_format)

        sheet.write(row+4, 2, 'GRAND TOTAL', header_format)
        sheet.write(row+4, 3, cash_total + card_total, total_format)

        row += 6  # Add spacing after GRAND TOTAL

        ######## SALESPERSON COLLECTION #########
        sheet.merge_range(row, 1, row, 5, 'SALESPERSON COLLECTION', yellow_format)
        row += 2

        # Dictionary to store salesperson collections
        salesperson_data = {}

        # Process POS Orders for salesperson collection
        for order in pos_orders:
            # Check for salesperson field - adjust field name as per your model
            salesperson = None
            if hasattr(order, 'salesperson_id') and order.salesperson_id:
                salesperson = order.salesperson_id
            elif hasattr(order, 'user_id') and order.user_id:
                salesperson = order.user_id
            
            if salesperson:
                if salesperson.id not in salesperson_data:
                    salesperson_data[salesperson.id] = {
                        'name': salesperson.name,
                        'cash': 0.0,
                        'card': 0.0,
                        'total': 0.0
                    }
                
                # Get payments for this order
                payment_ids_pos = self.env['pos.payment'].search([('pos_order_id', '=', order.id)])
                for payment in payment_ids_pos:
                    if len(order.lines.mapped('sale_order_origin_id')) == 0:  # Only non-SO linked orders
                        if payment.payment_method_id.name == 'Cash':
                            salesperson_data[salesperson.id]['cash'] += payment.amount
                        else:
                            salesperson_data[salesperson.id]['card'] += payment.amount
                        salesperson_data[salesperson.id]['total'] += payment.amount

        # Process Sales Orders for salesperson collection
        # Get all payments again for sales orders
        payment_ids_sales = self.env['account.payment'].search([
            ('date', '=', self.date),
            ('state', 'in', ['paid', 'in_process']),
        ])

        for payment in payment_ids_sales:
            if payment.reconciled_invoice_ids:
                for invoice in payment.reconciled_invoice_ids:
                    if invoice.invoice_origin:
                        sale_order = self.env['sale.order'].search([
                            ('name', '=', invoice.invoice_origin)
                        ], limit=1)
                        
                        if sale_order:
                            # Check for salesperson field - adjust field name as per your model
                            sales_person_id = None
                            if hasattr(sale_order, 'sales_person_id') and sale_order.sales_person_id:
                                sales_person_id = sale_order.sales_person_id
                            elif hasattr(sale_order, 'user_id') and sale_order.user_id:
                                sales_person_id = sale_order.user_id
                            if sales_person_id:
                                if sales_person_id.id not in salesperson_data:
                                    salesperson_data[sales_person_id.id] = {
                                        'name': sales_person_id.name,
                                        'cash': 0.0,
                                        'card': 0.0,
                                        'total': 0.0
                                    }
                                
                                # Add payment amount based on method
                                payment_amount = payment.amount if payment.payment_type == 'inbound' else -payment.amount
                                if payment.payment_method_line_id.name == 'Cash':
                                    salesperson_data[sales_person_id.id]['cash'] += payment_amount
                                else:
                                    salesperson_data[sales_person_id.id]['card'] += payment_amount
                                salesperson_data[sales_person_id.id]['total'] += payment_amount

        # Write salesperson collection table
        salesperson_headers = ['S.No', 'Salesperson Name', 'Cash Collection', 'Card Collection', 'Total Collection']
        for i, h in enumerate(salesperson_headers):
            sheet.write(row, i + 1, h, header_format)
        row += 1

        # Write data
        sn = 1
        total_sp_cash = 0.0
        total_sp_card = 0.0
        total_sp_total = 0.0
        
        salesperson_rows = []
        for sp_id, sp_data in salesperson_data.items():
            sheet.write(row, 1, sn)
            sheet.write(row, 2, sp_data['name'])
            sheet.write(row, 3, sp_data['cash'])
            sheet.write(row, 4, sp_data['card'])
            sheet.write(row, 5, sp_data['total'])
            
            salesperson_rows.append([sn, sp_data['name'], sp_data['cash'], sp_data['card'], sp_data['total']])
            
            total_sp_cash += sp_data['cash']
            total_sp_card += sp_data['card']
            total_sp_total += sp_data['total']
            
            sn += 1
            row += 1

        # Write totals
        sheet.write(row, 2, 'TOTAL', header_format)
        sheet.write(row, 3, total_sp_cash, total_format)
        sheet.write(row, 4, total_sp_card, total_format)
        sheet.write(row, 5, total_sp_total, total_format)

        row += 2

        # Calculate column widths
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

        # Add headers and data for SALESPERSON COLLECTION section
        all_rows.append(salesperson_headers)
        all_rows.extend(salesperson_rows)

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
        
        # Auto-adjust column width for Salesperson Name column (column 2)
        max_sp_name_length = 20
        for sp_id, sp_data in salesperson_data.items():
            max_sp_name_length = max(max_sp_name_length, len(sp_data['name']))
        sheet.set_column(2, 2, max_sp_name_length + 2)
        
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