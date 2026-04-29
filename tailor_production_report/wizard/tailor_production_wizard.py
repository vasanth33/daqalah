from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
import os
import base64
from io import BytesIO


class TailorProductionWizard(models.TransientModel):
    _name = 'tailor.production.wizard'
    _description = 'Tailor Production Report Wizard'

    start_date = fields.Date(
        string='Start Date',
        required=True,
        default=fields.Date.today
    )
    end_date = fields.Date(
        string='End Date',
        required=True,
        default=fields.Date.today
    )
    report_file = fields.Binary(
        string='Download Report',
        readonly=True
    )
    report_filename = fields.Char(
        string='Filename',
        readonly=True
    )

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for record in self:
            if record.start_date > record.end_date:
                raise ValidationError(_('Start Date cannot be later than End Date!'))

    def _unmerge_containing(self, ws, cell_ref):
        """Unmerge any merged range that contains the given cell reference.
        Returns the range string that was unmerged, or None."""
        for merged_range in list(ws.merged_cells.ranges):
            if cell_ref in merged_range:
                range_str = str(merged_range)
                ws.unmerge_cells(range_str)
                return range_str
        return None

    def _unmerge_overlapping_rows(self, ws, min_row, max_row):
        """Unmerge any merged range that overlaps with the given row range.
        Must be done before writing to data rows, otherwise template merges
        in those rows make the cells read-only MergedCell stubs."""
        for merged_range in list(ws.merged_cells.ranges):
            if merged_range.min_row <= max_row and merged_range.max_row >= min_row:
                ws.unmerge_cells(str(merged_range))

    def action_print_report(self):
        """Generate the tailor production report"""
        self.ensure_one()
        module_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        template_path = os.path.join(module_path, 'Tailor_calculation.xlsx')
        if not os.path.exists(template_path):
            raise UserError(_('Template file not found at: %s') % template_path)
        try:
            wb = openpyxl.load_workbook(template_path)
            ws = wb.active

            green_fill = PatternFill(start_color='FFAFE1AF', end_color='FFAFE1AF', fill_type='solid')
            yellow_fill = PatternFill(start_color='FFFFC000', end_color='FFFFC000', fill_type='solid')
            self._unmerge_containing(ws, 'B1')
            ws['B1'] = "DAQALAH MENS TAILORING"
            ws['B1'].alignment = Alignment(horizontal='center', vertical='center')
            ws['B1'].font = Font(bold=True, size=26)
            ws['B1'].fill = green_fill
            ws.merge_cells('B1:O1')
            self._unmerge_containing(ws, 'B2')
            start_date_formatted = self.start_date.strftime('%d/%m/%Y')
            end_date_formatted = self.end_date.strftime('%d/%m/%Y')
            ws['B2'] = f"{start_date_formatted} TO  {end_date_formatted} PCS WORK SALARY"
            ws['B2'].alignment = Alignment(horizontal='center', vertical='center')
            ws['B2'].font = Font(bold=True, size=22)
            ws['B2'].fill = green_fill
            ws.merge_cells('B2:O2')
            self._unmerge_containing(ws, 'N3')
            self._unmerge_containing(ws, 'N4')  # in case N3:O4 was merged

            from datetime import datetime as dt
            date_value = dt.combine(self.end_date, dt.min.time())
            ws['N3'] = date_value
            ws['N3'].number_format = 'MM/YY'
            ws['N3'].alignment = Alignment(horizontal='center', vertical='center')
            ws['N3'].font = Font(bold=True, size=22)
            ws['N3'].fill = yellow_fill
            ws.merge_cells('N3:O4')
            finished_lines = self.env['manufacturing.finished.line'].sudo().search([
                ('date', '>=', self.start_date),
                ('date', '<=', self.end_date)
            ])
            if not finished_lines:
                raise UserError(_('No data found for the selected date range.'))
            # Group data by tailor
            tailor_data = {}
            for line in finished_lines:
                tailor_name = line.tailor_id.name if line.tailor_id else 'Unknown'
                if tailor_name not in tailor_data:
                    tailor_data[tailor_name] = {
                        'column_d': 0.0,
                        'column_e': 0.0,
                        'column_f': 0.0,
                        'column_g': 0.0,
                        'column_h': 0.0,
                        'column_i': 0.0,
                        'column_j': 0.0,
                        'column_k': 0.0,
                        'column_l': 0.0,
                        'column_m': 0.0,
                        'total_amount': 0.0,
                    }
                product_name = line.mo_id.product_id.name if line.mo_id and line.mo_id.product_id else ''
                quantity = line.quantity or 0.0
                if product_name == 'Emirate - Bhat':
                    tailor_data[tailor_name]['column_e'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 28
                elif product_name == 'Kuwaity - Bhat':
                    tailor_data[tailor_name]['column_i'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 25
                elif product_name == 'Emirate - S':
                    tailor_data[tailor_name]['column_h'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 14
                elif product_name == 'Kuwaity - S':
                    tailor_data[tailor_name]['column_l'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 14
                elif product_name == 'Emirate - M':
                    tailor_data[tailor_name]['column_g'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 16
                elif product_name == 'Kuwaity - M':
                    tailor_data[tailor_name]['column_k'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 16
                elif product_name == 'Emirate - L':
                    tailor_data[tailor_name]['column_f'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 26
                elif product_name == 'Kuwaity - L':
                    tailor_data[tailor_name]['column_j'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 23
                elif product_name == 'Omani - L':
                    tailor_data[tailor_name]['column_m'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 30
            start_row = 6
            last_data_row = start_row + len(tailor_data) - 1
            self._unmerge_overlapping_rows(ws, start_row, last_data_row)
            for idx, (tailor_name, data) in enumerate(sorted(tailor_data.items())):
                row = start_row + idx
                ws[f'B{row}'] = tailor_name
                ws[f'C{row}'] = ''
                ws[f'D{row}'] = data['column_d']
                ws[f'E{row}'] = data['column_e']
                ws[f'F{row}'] = data['column_f']
                ws[f'G{row}'] = data['column_g']
                ws[f'H{row}'] = data['column_h']
                ws[f'I{row}'] = data['column_i']
                ws[f'J{row}'] = data['column_j']
                ws[f'K{row}'] = data['column_k']
                ws[f'L{row}'] = data['column_l']
                ws[f'M{row}'] = data['column_m']
                ws[f'N{row}'] = f'=D{row}+E{row}+F{row}+G{row}+H{row}+I{row}+J{row}+K{row}+L{row}+M{row}'
                ws[f'O{row}'] = data['total_amount']
            output = BytesIO()
            wb.save(output)
            output.seek(0)
            report_data = base64.b64encode(output.read())
            filename = f'Tailor_Production_{self.start_date}_{self.end_date}.xlsx'
            self.write({
                'report_file': report_data,
                'report_filename': filename,
            })
            return {
                'type': 'ir.actions.act_url',
                'url': f'/web/content/tailor.production.wizard/{self.id}/report_file/{filename}?download=true',
                'target': 'self',
            }
        except Exception as e:
            raise UserError(_('Error generating report: %s') % str(e))
