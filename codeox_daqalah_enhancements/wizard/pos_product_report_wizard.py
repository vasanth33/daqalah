# -*- coding: utf-8 -*-
# Product Sold report as Excel (same data and filters as the PDF).
import base64
import io

import xlsxwriter

from odoo import models, fields


class PosProductReportWizard(models.TransientModel):
    _inherit = 'pos.product.report.wizard'

    file_data = fields.Binary(string='Excel Report', readonly=True)
    file_name = fields.Char(string='File Name', readonly=True)

    def action_download_excel(self):
        """Same data and filters as the PDF, downloaded as an Excel file."""
        self.ensure_one()
        data = self._get_report_data()

        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer, {'in_memory': True})
        sheet = workbook.add_worksheet('Product Sold Report')

        # Same look as the PDF: centred title and period, light-blue branch
        # band with a blue left bar and "Net Total", grey category heading,
        # light-grey table header, blue "Branch Total" band.
        title_format = workbook.add_format({
            'bold': True, 'align': 'center', 'valign': 'vcenter', 'font_size': 18,
        })
        period_format = workbook.add_format({
            'align': 'center', 'valign': 'vcenter', 'font_size': 12,
            'font_color': '#6C757D',
        })
        branch_format = workbook.add_format({
            'valign': 'vcenter', 'font_size': 16, 'bg_color': '#E8F4FD',
            'left': 5, 'left_color': '#2196F3',
        })
        branch_name_format = workbook.add_format({'font_size': 16})
        branch_net_format = workbook.add_format({'font_size': 11})
        heading_format = workbook.add_format({
            'bold': True, 'font_size': 13, 'font_color': '#555555',
        })
        header_format = workbook.add_format({
            'bold': True, 'align': 'left', 'valign': 'vcenter',
            'bg_color': '#F5F5F5', 'border': 1,
        })
        header_right_format = workbook.add_format({
            'bold': True, 'align': 'right', 'valign': 'vcenter',
            'bg_color': '#F5F5F5', 'border': 1,
        })
        text_format = workbook.add_format({'border': 1})
        number_format = workbook.add_format({'border': 1, 'num_format': '0.00'})
        percent_format = workbook.add_format({'border': 1, 'num_format': '0.00"%"'})
        bold_number_format = workbook.add_format({
            'border': 1, 'bold': True, 'num_format': '0.00'})
        cat_total_label = workbook.add_format({
            'bold': True, 'bg_color': '#F9F9F9', 'border': 1})
        cat_total_number = workbook.add_format({
            'bold': True, 'bg_color': '#F9F9F9', 'border': 1, 'num_format': '0.00'})
        branch_total_label = workbook.add_format({
            'bold': True, 'bg_color': '#E3F2FD', 'border': 1})
        branch_total_number = workbook.add_format({
            'bold': True, 'bg_color': '#E3F2FD', 'border': 1, 'num_format': '0.00'})
        summary_title_format = workbook.add_format({'bold': True, 'font_size': 16})

        columns = [
            ('#', False), ('Product', False), ('Ref', False),
            ('Unit Price', True), ('Qty', True), ('UoM', False),
            ('Subtotal', True), ('Disc %', True), ('Disc Amt', True),
            ('Net Amount', True),
        ]
        last_col = len(columns) - 1
        row = 0

        sheet.set_row(row, 28)
        sheet.merge_range(row, 0, row, last_col, 'Product Sold Report', title_format)
        row += 1
        sheet.merge_range(
            row, 0, row, last_col,
            'Period: %s \u2014 %s' % (data['date_from'], data['date_to']),
            period_format)
        row += 1

        if not data['branch_records']:
            row += 1
            sheet.merge_range(
                row, 0, row, last_col,
                'No POS sales found for the selected period / filters.',
                period_format)
            row += 1

        for branch in data['branch_records']:
            row += 1
            # Branch band: "AL AIN STORE   Net Total: 64990.01"
            sheet.set_row(row, 26)
            sheet.merge_range(row, 0, row, last_col, '', branch_format)
            sheet.write_rich_string(
                row, 0,
                branch_name_format, branch['branch'] or 'Unknown Branch',
                branch_net_format,
                '   Net Total: %.2f' % branch['branch_net'],
                branch_format)
            row += 1
            for cat in branch['category_records']:
                row += 1
                sheet.write(row, 0, cat['category'] or 'Uncategorised', heading_format)
                row += 1
                for col, (name, right) in enumerate(columns):
                    sheet.write(
                        row, col, name, header_right_format if right else header_format)
                row += 1
                for index, prod in enumerate(cat['products'], start=1):
                    sheet.write(row, 0, index, text_format)
                    sheet.write(row, 1, prod['name'], text_format)
                    sheet.write(row, 2, prod['reference'], text_format)
                    sheet.write(row, 3, prod['unit_price'], number_format)
                    sheet.write(row, 4, prod['qty'], number_format)
                    sheet.write(row, 5, prod['unit'], text_format)
                    sheet.write(row, 6, prod['subtotal'], number_format)
                    sheet.write(row, 7, prod['discount'], percent_format)
                    sheet.write(row, 8, prod['discount_amt'], number_format)
                    sheet.write(row, 9, prod['net_amount'], bold_number_format)
                    row += 1
                sheet.merge_range(row, 0, row, 3, 'Category Total', cat_total_label)
                sheet.write(row, 4, cat['cat_qty'], cat_total_number)
                sheet.write(row, 5, '', cat_total_number)
                sheet.write(row, 6, cat['cat_subtotal'], cat_total_number)
                sheet.merge_range(row, 7, row, 8, '', cat_total_number)
                sheet.write(row, 9, cat['cat_net'], cat_total_number)
                row += 1
            row += 1
            # Branch total band: label, Qty, Net
            sheet.merge_range(
                row, 0, row, 5,
                'Branch Total \u2014 %s' % (branch['branch'] or ''),
                branch_total_label)
            sheet.merge_range(
                row, 6, row, 7, 'Qty: %.2f' % branch['branch_qty'], branch_total_label)
            sheet.merge_range(
                row, 8, row, 9, 'Net: %.2f' % branch['branch_net'], branch_total_label)
            row += 2

        # ---- Product summary of all branches ----
        row += 1
        sheet.write(row, 0, 'Product Summary (All Branches)', summary_title_format)
        row += 1
        summary_columns = [
            ('#', False), ('Product', False), ('Ref', False),
            ('Total Qty', True), ('UoM', False), ('Subtotal', True),
            ('Net Amount', True),
        ]
        for col, (name, right) in enumerate(summary_columns):
            sheet.write(row, col, name, header_right_format if right else header_format)
        row += 1
        for index, prod in enumerate(data['product_summary'], start=1):
            sheet.write(row, 0, index, text_format)
            sheet.write(row, 1, prod['name'], text_format)
            sheet.write(row, 2, prod['reference'], text_format)
            sheet.write(row, 3, prod['qty'], number_format)
            sheet.write(row, 4, prod['unit'], text_format)
            sheet.write(row, 5, prod['subtotal'], number_format)
            sheet.write(row, 6, prod['net_amount'], bold_number_format)
            row += 1
        sheet.merge_range(row, 0, row, 2, 'Grand Total', cat_total_label)
        sheet.write(row, 3, data['grand_qty'], cat_total_number)
        sheet.write(row, 4, '', cat_total_number)
        sheet.write(row, 5, data['grand_subtotal'], cat_total_number)
        sheet.write(row, 6, data['grand_net'], cat_total_number)

        sheet.set_column(0, 0, 7)
        sheet.set_column(1, 1, 45)
        sheet.set_column(2, 2, 16)
        sheet.set_column(3, 9, 14)
        sheet.freeze_panes(2, 0)
        # Printing: one page wide, centred.
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)
        sheet.center_horizontally()

        workbook.close()
        self.file_data = base64.b64encode(buffer.getvalue())
        self.file_name = 'Product-Sold-Report-%s-to-%s.xlsx' % (
            data['date_from'], data['date_to'])
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/file_data/%s?download=true' % (
                self._name, self.id, self.file_name),
            'target': 'new',
        }
