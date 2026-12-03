# -*- coding: utf-8 -*-
# Daily Sales Report: a return (credit note) is reported once.
#
# `action_generate_excel` below REPLACES the method of `daily_sales_xlsx` (it does not call
# super): the report is one long method and the three credit-note loops could not be hooked.
# It is the original code plus these changes only:
#   * every credit note is reported once (`reported_cn_ids`) and only on the day it was
#     refunded (`_cn_belongs_to_report_date`);
#   * a refund payment that settles a credit note is not listed or deducted a second time
#     (sales rows and salesperson collection);
#   * the salesperson deduction is done once, from the credit note rows;
#   * GRAND TOTAL = cash + card (they are already net of the returns);
#   * the cash/card split of a credit note uses the refund payment's method.
import base64
import io
import logging

import xlsxwriter

from odoo import models

_logger = logging.getLogger(__name__)


class DailySalesWizard(models.TransientModel):
    _inherit = 'daily.sales.wizard'

    PAYMENT_STATES = ['posted', 'paid', 'in_process', 'reconciled']

    def _get_paid_credit_notes(self, invoice_ids):
        # Only the returns of the report date: a return made on another day
        # must not be repeated in this day's report.
        credit_notes = super()._get_paid_credit_notes(invoice_ids)
        return credit_notes.filtered(self._cn_belongs_to_report_date)

    def _get_cn_payments(self, cn):
        """Refund payments that settled the credit note."""
        return self.env['account.payment'].sudo().search([
            ('reconciled_invoice_ids', 'in', cn.ids),
            ('state', 'in', self.PAYMENT_STATES),
        ])

    def _cn_belongs_to_report_date(self, cn):
        """A return is reported on the day it was refunded; a credit note
        without any refund payment is reported on its own date."""
        payments = self._get_cn_payments(cn)
        if payments:
            return any(p.date == self.date for p in payments)
        return cn.invoice_date == self.date

    def _get_cn_method(self, cn, default=''):
        """Payment method name used to refund the credit note."""
        for payment in self._get_cn_payments(cn):
            if payment.payment_method_line_id:
                return payment.payment_method_line_id.name
        return default

    def action_generate_excel(self):
        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer)
        sheet = workbook.add_worksheet('Daily Sales Report')
        header_format = workbook.add_format({
            'bold': True, 'align': 'center', 'valign': 'vcenter',
            'bg_color': '#B4B7D1', 'border': 1
        })
        yellow_format = workbook.add_format({
            'bold': True, 'align': 'center', 'valign': 'vcenter',
            'bg_color': '#FFFF00', 'border': 1
        })
        title_format = workbook.add_format({
            'bold': True, 'align': 'center', 'valign': 'vcenter',
            'bg_color': '#D3D3D3', 'font_size': 14
        })
        total_format = workbook.add_format({
            'bold': True, 'align': 'right', 'valign': 'vcenter',
            'bg_color': '#D3D3D3', 'font_size': 14
        })

        date_str = self.date.strftime('%d-%m-%y')
        row = 0
        sheet.merge_range(row, 1, row, 7, f'Daily Report for {date_str}', title_format)
        row += 2
        ######## POS Section #########
        sheet.merge_range(row, 1, row, 5, 'POS', yellow_format)
        row += 2
        company_ids = self.env.context.get('allowed_company_ids', self.env.company.ids)
        pos_orders = self.env['pos.order'].search([
            ('date_order', '>=', f'{self.date} 00:00:00'),
            ('date_order', '<=', f'{self.date} 23:59:59'),
            ('state', '!=', 'draft'),
            ('company_id', 'in', company_ids)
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

        headers = ['S.No', 'Bill No', 'Customer Name', 'Total Sales Amount',
                   'Total Collection Amount', 'Mode of Payment', 'Balance']
        for i, h in enumerate(headers):
            sheet.write(row, i + 1, h, header_format)
        row += 1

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
        sheet.merge_range(row, 1, row, 5, 'SALES ORDER', yellow_format)
        row += 2
        sales_lines = []
        salepayments = {}
        sn = 1
        sale_total = 0
        processed_sale_orders = set()
        reported_cn_ids = set()   # every credit note is reported only once
        delivery_orders = self.env['stock.picking'].search([
            ('delivered_date', '=', self.date),
            ('delivered_date', '!=', False),
            ('picking_type_code', '=', 'outgoing'),
            ('state', '=', 'done'),
            ('company_id', 'in', company_ids),
            ('is_store','=',True)
        ])
        for delivery in delivery_orders:
            sale_order = delivery.sudo().sale_id
            if not sale_order:
                continue

            processed_sale_orders.add(sale_order.id)

            invoice_ids = self.env['account.move'].search([
                ('invoice_origin', '=', sale_order.name),
                ('move_type', '=', 'out_invoice'),
                ('company_id', 'in', company_ids)
            ])
        
            collection_amount = 0.0
            previous_collection_amount = 0.0
            payment_method = ''
            total_paid = 0.0
            payment_exists = False

            for invoice in invoice_ids:
                payment_ids = self.env['account.payment'].search([
                    ('invoice_ids', 'in', invoice.ids), ('date', '=', self.date),
                    ('company_id', 'in', company_ids),
                    ('state', 'in', ['posted', 'reconciled', 'paid', 'in_process'])
                ])
                if not payment_ids:
                    payment_ids = self.env['account.payment'].search([
                        ('invoice_ids', 'in', invoice.ids),('date','=',self.date),
                        ('state', 'in', ['posted', 'reconciled', 'paid', 'in_process'])
                    ])
                previous_payment_ids = self.env['account.payment'].search([
                    ('invoice_ids', 'in', invoice.ids), ('date', '<', self.date),
                    ('company_id', 'in', company_ids),
                    ('state', 'in', ['posted', 'reconciled', 'paid', 'in_process'])
                ])
                if not previous_payment_ids:
                    previous_payment_ids = self.env['account.payment'].search([
                        ('reconciled_invoice_ids', 'in', invoice.ids), ('date', '<', self.date),
                        ('company_id', 'in', company_ids),
                        ('state', 'in', ['posted', 'reconciled', 'paid', 'in_process'])
                    ])

                for payment in payment_ids:
                    payment_exists = True
                    payment_amount = payment.amount if payment.payment_type == 'inbound' else -payment.amount
                    total_paid += payment_amount
                    collection_amount += payment_amount
                    if payment.payment_method_line_id and not payment_method:
                        payment_method = payment.payment_method_line_id.name

                for payment in previous_payment_ids:
                    previous_payment_amount = payment.amount if payment.payment_type == 'inbound' else -payment.amount
                    previous_collection_amount += previous_payment_amount

            if not payment_exists:
                collection_amount = 0.0

            if collection_amount > 0:
                if payment_method == 'Cash':
                    cash_total += collection_amount
                else:
                    card_total += collection_amount

            balance_amount = (sale_order.amount_total - total_paid) if collection_amount > 0 else 0

            sales_lines.append([
                sn,
                sale_order.bill_number_full,
                sale_order.partner_id.name or '',
                sale_order.amount_total,
                collection_amount,
                payment_method,
                balance_amount
            ])
            sn += 1
            sale_total += collection_amount

            # ---- Credit notes for this sale order ----
            credit_notes = self._get_paid_credit_notes(invoice_ids)
            for cn in credit_notes:
                if cn.id in reported_cn_ids:
                    continue
                reported_cn_ids.add(cn.id)
                cn_amount = cn.amount_total
                cn_method = self._get_cn_method(cn, payment_method)

                if cn_method == 'Cash':
                    cash_total -= cn_amount
                else:
                    card_total -= cn_amount
                sale_total -= cn_amount

                sales_lines.append({
                    '_is_cn': True,
                    'name': cn.name,
                    'bill_no': sale_order.bill_number_full or cn.name,
                    'customer': sale_order.partner_id.name or '',
                    'so_name': sale_order.name,
                    'amount': -cn_amount,
                    'method': cn_method,
                })

        # ---- Second pass: payments not linked to deliveries ----
        payment_ids = self.env['account.payment'].search([
            ('date', '=', self.date),
            ('company_id', 'in', company_ids),
            ('state', 'in', ['paid', 'in_process', 'posted', 'reconciled']),
            ('payment_type', 'in', ['inbound', 'outbound']),
        ])

        for payment in payment_ids:
            if payment.journal_id.name == 'Customer Advance':
                continue
            # A refund payment that settles a credit note is already reported
            # by the credit note row, so it must not be listed a second time.
            if payment.reconciled_invoice_ids.filtered(
                    lambda m: m.move_type == 'out_refund' and m.state == 'posted'):
                continue
            sale_amount = 0.0
            sale_order = None
            if payment.reconciled_invoice_ids:
                origin = payment.reconciled_invoice_ids[0].invoice_origin
                if origin:
                    sale_order = self.env['sale.order'].search(
                        [('name', '=', origin)], limit=1)
                    if sale_order:
                        if sale_order.id in processed_sale_orders:
                            continue
                        sale_amount = sale_order.amount_total
                        processed_sale_orders.add(sale_order.id)
            if not sale_order:
                continue

            payment_amount = payment.amount if payment.payment_type == 'inbound' else -payment.amount
            if payment.payment_method_line_id and payment.payment_method_line_id.name == 'Cash':
                cash_total += payment_amount
            else:
                card_total += payment_amount

            balance_amount = sum(inv.amount_residual for inv in payment.reconciled_invoice_ids)

            sales_lines.append([
                sn,
                sale_order.bill_number_full if sale_order else payment.name,
                payment.partner_id.name or '',
                sale_amount,
                payment_amount,
                payment.payment_method_line_id.name if payment.payment_method_line_id else '',
                balance_amount
            ])
            sn += 1
            sale_total += payment_amount

            # ---- Credit notes for this sale order (separate rows) ----
            so_invoice_ids = payment.reconciled_invoice_ids.filtered(
                lambda inv: inv.move_type == 'out_invoice')
            credit_notes = self._get_paid_credit_notes(so_invoice_ids)
            for cn in credit_notes:
                if cn.id in reported_cn_ids:
                    continue
                reported_cn_ids.add(cn.id)
                cn_amount = cn.amount_total
                cn_method = self._get_cn_method(
                    cn, payment.payment_method_line_id.name if payment.payment_method_line_id else '')

                if cn_method == 'Cash':
                    cash_total -= cn_amount
                else:
                    card_total -= cn_amount
                sale_total -= cn_amount

                sales_lines.append({
                    '_is_cn': True,
                    'name': cn.name,
                    'bill_no': sale_order.bill_number_full or cn.name,
                    'customer': sale_order.partner_id.name or '',
                    'so_name': sale_order.name,
                    'amount': -cn_amount,
                    'method': cn_method,
                })
        cn_pmts = self.env['account.payment'].sudo().search([
            ('date', '=', self.date),
            ('state', 'in', ['posted', 'paid', 'in_process', 'reconciled']),
            ('company_id', 'in', company_ids),
        ])
        cn_move_ids = set()
        cn_pmt_map = {}   # cn_move_id → payment (for method lookup)
        for pmt in cn_pmts:
            for inv in pmt.reconciled_invoice_ids:
                if inv.move_type == 'out_refund' and inv.state == 'posted':
                    cn_move_ids.add(inv.id)
                    cn_pmt_map[inv.id] = pmt
        standalone_cns = self.env['account.move'].sudo().browse(list(cn_move_ids))
        for cn in standalone_cns:
            if cn.id in reported_cn_ids:
                continue
            reported_cn_ids.add(cn.id)

            cn_amount = cn.amount_total
            cn_method = ''
            so_name = ''
            bill_no = ''
            if cn.reversed_entry_id:
                src_inv = cn.reversed_entry_id
                if src_inv.invoice_origin:
                    so_name = src_inv.invoice_origin
            if not so_name and cn.invoice_origin:
                so_name = cn.invoice_origin

            if not so_name:
                partner_invoices = self.env['account.move'].sudo().search([
                    ('partner_id', '=', cn.partner_id.id),
                    ('move_type', '=', 'out_invoice'),
                    ('state', '=', 'posted'),
                    ('company_id', 'in', company_ids),
                ], limit=1)
                if partner_invoices and partner_invoices[0].invoice_origin:
                    so_name = partner_invoices[0].invoice_origin

            # Resolve bill_number_full from SO
            if so_name:
                so = self.env['sale.order'].sudo().search(
                    [('name', '=', so_name)], limit=1)
                if so:
                    bill_no = so.bill_number_full or so_name
            if not bill_no:
                bill_no = cn.name

            # Resolve payment method
            pmt = cn_pmt_map.get(cn.id)
            if pmt and pmt.payment_method_line_id:
                cn_method = pmt.payment_method_line_id.name
            else:
                cn_payments = self.env['account.payment'].sudo().search([
                    ('reconciled_invoice_ids', 'in', cn.ids),
                    ('state', 'in', ['posted', 'paid', 'in_process', 'reconciled']),
                ], limit=1)
                if cn_payments and cn_payments[0].payment_method_line_id:
                    cn_method = cn_payments[0].payment_method_line_id.name

            if cn_method == 'Cash':
                cash_total -= cn_amount
            else:
                card_total -= cn_amount
            sale_total -= cn_amount

            sales_lines.append({
                '_is_cn': True,
                'name': cn.name,
                'bill_no': bill_no,
                'customer': cn.partner_id.name or '',
                'so_name': so_name,
                'amount': -cn_amount,
                'method': cn_method,
            })
        # ---- Write sales section ----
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
        refund_amount = 0.0
        for l in sales_lines:
            if isinstance(l, dict) and l.get('_is_cn'):
                if l['amount'] < 0:
                    amount = -l['amount']
                else:
                    amount = l['amount']    
                # Credit note — separate row, negative collection, blank S.No & Total Sales
                sheet.write(row, 1, sn)
                sheet.write(row, 2, l.get('bill_no', l['name']))
                sheet.write(row, 3, l['customer'])
                sheet.write(row, 4, amount)
                sheet.write(row, 5, l['amount'])    # negative
                sheet.write(row, 6, l['method'])
                sheet.write(row, 7, 0.0)
                sale_adv += l['amount']             # reduces net collection
                refund_amount += abs(l['amount'])
            else:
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

        ######## ADVANCE PAYMENTS #######
        sheet.merge_range(row, 1, row, 5, 'ADVANCE PAYMENTS', yellow_format)
        row += 2

        accpayments = {}
        acc_lines = []
        sn = 1
        payments_acc = self.env['account.payment'].search([
            ('date', '=', self.date),
            ('payment_type', '=', 'inbound'),
            ('company_id', 'in', company_ids),
            ('state', 'in', ['posted', 'reconciled', 'paid', 'in_process'])
        ])
        acc_total = 0

        for p in payments_acc:
            if p.amount > 0 and p.journal_id.name == 'Customer Advance':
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
        sheet.write(row + 1, 2, 'TOTAL CASH COLLECTION', header_format)
        sheet.write(row + 1, 3, cash_total, total_format)

        sheet.write(row + 2, 2, 'TOTAL VISA COLLECTION', header_format)
        sheet.write(row + 2, 3, card_total, total_format)

        sheet.write(row + 3, 2, 'TOTAL REFUND', header_format)
        sheet.write(row + 3, 3, -refund_amount, total_format)
        
        sheet.write(row + 5, 2, 'GRAND TOTAL', header_format)
        # cash_total and card_total are already net of the returns, so the
        # refund must not be subtracted a second time here.
        sheet.write(row + 5, 3, cash_total + card_total, total_format)
        row += 7

        ######## SALESPERSON COLLECTION #########
        sheet.merge_range(row+3, 1, row, 5, 'SALESPERSON COLLECTION', yellow_format)
        row += 4

        salesperson_data = {}

        for order in pos_orders:
            salesperson = None
            if hasattr(order, 'salesperson_id') and order.salesperson_id:
                salesperson = order.salesperson_id
            elif hasattr(order, 'user_id') and order.user_id:
                salesperson = order.user_id

            if salesperson:
                if salesperson.id not in salesperson_data:
                    salesperson_data[salesperson.id] = {
                        'name': salesperson.name, 'cash': 0.0, 'card': 0.0, 'total': 0.0
                    }
                payment_ids_pos = self.env['pos.payment'].search([('pos_order_id', '=', order.id)])
                for payment in payment_ids_pos:
                    if len(order.lines.mapped('sale_order_origin_id')) == 0:
                        if payment.payment_method_id.name == 'Cash':
                            salesperson_data[salesperson.id]['cash'] += payment.amount
                        else:
                            salesperson_data[salesperson.id]['card'] += payment.amount
                        salesperson_data[salesperson.id]['total'] += payment.amount

        payment_ids_sales = self.env['account.payment'].search([
            ('date', '=', self.date),
            ('company_id', 'in', company_ids),
            ('state', 'in', ['posted', 'reconciled', 'paid', 'in_process'])
        ])
        processed_payments_sp = set()

        for payment in payment_ids_sales:
            if payment.id in processed_payments_sp:
                continue
            if not payment.reconciled_invoice_ids:
                continue
            # Refunds of credit notes are deducted once below, from the
            # credit note rows, not a second time from the refund payment.
            if payment.reconciled_invoice_ids.filtered(lambda m: m.move_type == 'out_refund'):
                continue

            sale_order = None
            for invoice in payment.reconciled_invoice_ids:
                if invoice.invoice_origin:
                    sale_order = self.env['sale.order'].search(
                        [('name', '=', invoice.invoice_origin)], limit=1)
                    if sale_order:
                        break

            if not sale_order:
                continue

            sales_person_id = None
            if hasattr(sale_order, 'sales_person_id') and sale_order.sales_person_id:
                sales_person_id = sale_order.sales_person_id
            elif hasattr(sale_order, 'user_id') and sale_order.user_id:
                sales_person_id = sale_order.user_id

            if sales_person_id:
                if sales_person_id.id not in salesperson_data:
                    salesperson_data[sales_person_id.id] = {
                        'name': sales_person_id.name, 'cash': 0.0, 'card': 0.0, 'total': 0.0
                    }
                payment_amount = payment.amount if payment.payment_type == 'inbound' else -payment.amount
                if payment.payment_method_line_id and payment.payment_method_line_id.name == 'Cash':
                    salesperson_data[sales_person_id.id]['cash'] += payment_amount
                else:
                    salesperson_data[sales_person_id.id]['card'] += payment_amount
                salesperson_data[sales_person_id.id]['total'] += payment_amount

            processed_payments_sp.add(payment.id)

        # ---- Deduct every credit note once from the salesperson of its sale order ----
        for cn_line in sales_lines:
            if not (isinstance(cn_line, dict) and cn_line.get('_is_cn') and cn_line.get('so_name')):
                continue
            cn_order = self.env['sale.order'].sudo().search(
                [('name', '=', cn_line['so_name'])], limit=1)
            if not cn_order:
                continue
            cn_salesperson = None
            if hasattr(cn_order, 'sales_person_id') and cn_order.sales_person_id:
                cn_salesperson = cn_order.sales_person_id
            elif hasattr(cn_order, 'user_id') and cn_order.user_id:
                cn_salesperson = cn_order.user_id
            if not cn_salesperson:
                continue
            if cn_salesperson.id not in salesperson_data:
                salesperson_data[cn_salesperson.id] = {
                    'name': cn_salesperson.name, 'cash': 0.0, 'card': 0.0, 'total': 0.0
                }
            cn_amt = abs(cn_line['amount'])
            if cn_line['method'] == 'Cash':
                salesperson_data[cn_salesperson.id]['cash'] -= cn_amt
            else:
                salesperson_data[cn_salesperson.id]['card'] -= cn_amt
            salesperson_data[cn_salesperson.id]['total'] -= cn_amt

        salesperson_headers = ['S.No', 'Salesperson Name', 'Cash Collection',
                               'Card Collection', 'Total Collection']
        for i, h in enumerate(salesperson_headers):
            sheet.write(row, i + 1, h, header_format)
        row += 1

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
            salesperson_rows.append([sn, sp_data['name'], sp_data['cash'],
                                     sp_data['card'], sp_data['total']])
            total_sp_cash  += sp_data['cash']
            total_sp_card  += sp_data['card']
            total_sp_total += sp_data['total']
            sn += 1
            row += 1

        sheet.write(row, 2, 'TOTAL', header_format)
        sheet.write(row, 3, total_sp_cash, total_format)
        sheet.write(row, 4, total_sp_card, total_format)
        sheet.write(row, 5, total_sp_total, total_format)
        row += 2

        # Column widths
        all_rows = []
        all_rows.append(headers)
        all_rows.extend(pos_line_data)
        all_rows.append(headers)
        all_rows.extend([l for l in sales_lines if not (isinstance(l, dict) and l.get('_is_cn'))])
        all_rows.append(acc_headers)
        all_rows.extend(acc_lines)
        all_rows.append(salesperson_headers)
        all_rows.extend(salesperson_rows)

        col_widths = {}
        for row_data in all_rows:
            for idx, val in enumerate(row_data):
                text_length = len(str(val)) if val is not None else 0
                col_widths[idx] = max(col_widths.get(idx, 0), text_length)

        for col_idx, width in col_widths.items():
            sheet.set_column(col_idx + 1, col_idx + 1, width + 2)

        sheet.set_column(1, 1, 22)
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
