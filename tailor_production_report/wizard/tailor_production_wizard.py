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

    def action_print_report(self):
        """Generate the tailor production report"""
        self.ensure_one()
        module_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        template_path = os.path.join(module_path, 'Tailor_calculation.xlsx')
        if not os.path.exists(template_path):
            raise UserError(_('Template file not found at: %s') % template_path)
        try:
            # Load the template
            wb = openpyxl.load_workbook(template_path)
            ws = wb.active
            
            green_fill = PatternFill(start_color='FFAFE1AF', end_color='FFAFE1AF', fill_type='solid')
            
            # Handle B1:N1 merge for title
            b1_merged = False
            for merged_range in list(ws.merged_cells.ranges):
                if 'B1' in merged_range:
                    ws.unmerge_cells(str(merged_range))
                    b1_merged = True
                    break
            
            # Set title in B1
            ws['B1'] = "DAQALAH MENS TAILORING"
            ws['B1'].alignment = Alignment(horizontal='center', vertical='center')
            ws['B1'].font = Font(bold=True, size=26)
            ws['B1'].fill = green_fill
            
            # Merge B1:N1
            ws.merge_cells('B1:N1')
            
            # Apply green fill to all cells in merged range
            for col in range(2, 15):  # B to N
                ws.cell(row=1, column=col).fill = green_fill
            
            # Format dates as DD/MM/YYYY
            start_date_formatted = self.start_date.strftime('%d/%m/%Y')
            end_date_formatted = self.end_date.strftime('%d/%m/%Y')
            
            # Handle B2:N2 merge for subtitle with date range
            b2_merged = False
            for merged_range in list(ws.merged_cells.ranges):
                if 'B2' in merged_range:
                    ws.unmerge_cells(str(merged_range))
                    b2_merged = True
                    break
            
            # Set subtitle with date range in B2
            ws['B2'] = f"{start_date_formatted} TO  {end_date_formatted} PCS WORK SALARY"
            ws['B2'].alignment = Alignment(horizontal='center', vertical='center')
            ws['B2'].font = Font(bold=True, size=22)
            ws['B2'].fill = green_fill
            
            # Merge B2:N2
            ws.merge_cells('B2:N2')
            
            # Apply green fill to all cells in merged range
            for col in range(2, 15):  # B to N
                ws.cell(row=2, column=col).fill = green_fill
            
            # Handle M3:N3 merged cell
            m3_merged = False
            for merged_range in list(ws.merged_cells.ranges):
                if 'M3' in merged_range:
                    ws.unmerge_cells(str(merged_range))
                    m3_merged = True
                    break
            # Set end_date in M3
            if self.end_date:
                # Convert string date to Excel date format
                from datetime import datetime as dt
                # Create a datetime object from the date
                date_value = dt.combine(self.end_date, dt.min.time())
                # Set the actual date value
                ws['M3'] = date_value
                # Apply custom number format to display as MM/YY
                ws['M3'].number_format = 'MM/YY'
                
                # Center align the cell
                ws['M3'].alignment = Alignment(horizontal='center', vertical='center')
                
                # Add bold font
                ws['M3'].font = Font(bold=True, size=22)
                
                # Add background color (yellow)
                ws['M3'].fill = PatternFill(start_color='FFFF00', end_color='FFFF00', fill_type='solid')
            
            # Re-merge if it was merged
            if m3_merged:
                ws.merge_cells('M3:N4')
                # Reapply yellow fill
                ws.cell(row=3, column=13).fill = PatternFill(start_color='FFFFC000', end_color='FFFFC000', fill_type='solid')
                ws.cell(row=3, column=14).fill = PatternFill(start_color='FFFFC000', end_color='FFFFC000', fill_type='solid')
            
            # Handle M4:N4 merged cell (if exists)
            for merged_range in list(ws.merged_cells.ranges):
                if 'M4' in merged_range and 'M4:N4' not in str(merged_range):
                    # Keep it merged, don't modify
                    pass
            
            # Fetch data from manufacturing.finished.line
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
                
                # Initialize tailor entry if not exists
                if tailor_name not in tailor_data:
                    tailor_data[tailor_name] = {
                        'column_c': 0.0,  # Tathrees
                        'column_d': 0.0,  # Sada bath
                        'column_e': 0.0,  # Small
                        'column_f': 0.0,  # Medium
                        'column_g': 0.0,  # Large
                        'column_h': 0.0,  # Large Omani
                        'column_i': 0.0,  # Shirt
                        'column_j': 0.0,  # Jalabiya
                        'column_k': 0.0,  # Repair
                        'column_l': 0.0,  # Mogaser
                        'total_amount': 0.0
                    }
                
                # Add quantities based on product type
                product_name = line.mo_id.product_id.name if line.mo_id and line.mo_id.product_id else ''
                quantity = line.quantity or 0.0
                
                # Emirate - Bhat (Column D)
                if product_name == 'Emirate - Bhat':
                    tailor_data[tailor_name]['column_d'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 28
                
                # Kuwaity - Bhat (Column D)
                elif product_name == 'Kuwaity - Bhat':
                    tailor_data[tailor_name]['column_d'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 25
                
                # Emirate - S (Column E)
                elif product_name == 'Emirate - S':
                    tailor_data[tailor_name]['column_e'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 14
                
                # Kuwaity - S (Column E)
                elif product_name == 'Kuwaity - S':
                    tailor_data[tailor_name]['column_e'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 14
                
                # Emirate - M (Column F)
                elif product_name == 'Emirate - M':
                    tailor_data[tailor_name]['column_f'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 16
                
                # Kuwaity - M (Column F)
                elif product_name == 'Kuwaity - M':
                    tailor_data[tailor_name]['column_f'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 16
                
                # Emirate - L (Column G)
                elif product_name == 'Emirate - L':
                    tailor_data[tailor_name]['column_g'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 26
                
                # Kuwaity - L (Column G)
                elif product_name == 'Kuwaity - L':
                    tailor_data[tailor_name]['column_g'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 23
                
                # Omani - L (Column H)
                elif product_name == 'Omani - L':
                    tailor_data[tailor_name]['column_h'] += quantity
                    tailor_data[tailor_name]['total_amount'] += quantity * 30
            
            # Starting row for data entry (row 6 in Excel, index 6 in openpyxl)
            start_row = 6
            
            # Populate data in Excel - one row per tailor
            for idx, (tailor_name, data) in enumerate(sorted(tailor_data.items())):
                row = start_row + idx
                
                # Column B: Tailor Name
                ws[f'B{row}'] = tailor_name
                
                # Column C: Tathrees
                ws[f'C{row}'] = data['column_c']
                
                # Column D: Sada bath
                ws[f'D{row}'] = data['column_d']
                
                # Column E: Small
                ws[f'E{row}'] = data['column_e']
                
                # Column F: Medium
                ws[f'F{row}'] = data['column_f']
                
                # Column G: Large
                ws[f'G{row}'] = data['column_g']
                
                # Column H: Large (Omani)
                ws[f'H{row}'] = data['column_h']
                
                # Column I: Shirt
                ws[f'I{row}'] = data['column_i']
                
                # Column J: Jalabiya
                ws[f'J{row}'] = data['column_j']
                
                # Column K: Repair
                ws[f'K{row}'] = data['column_k']
                
                # Column L: Mogaser
                ws[f'L{row}'] = data['column_l']
                
                # Column M: Total (formula will auto-calculate)
                ws[f'M{row}'] = f'=C{row}+D{row}+E{row}+F{row}+G{row}+H{row}+I{row}+J{row}+K{row}+L{row}'
                
                # Column N: Total Amount
                ws[f'N{row}'] = data['total_amount']
            
            # Save to BytesIO
            output = BytesIO()
            wb.save(output)
            output.seek(0)
            
            # Encode to base64
            report_data = base64.b64encode(output.read())
            
            # Generate filename with date range
            filename = f'Tailor_Production_{self.start_date}_{self.end_date}.xlsx'
            
            # Update wizard with file
            self.write({
                'report_file': report_data,
                'report_filename': filename
            })
            
            # Return action to download
            return {
                'type': 'ir.actions.act_url',
                'url': f'/web/content/tailor.production.wizard/{self.id}/report_file/{filename}?download=true',
                'target': 'self',
            }
            
        except Exception as e:
            raise UserError(_('Error generating report: %s') % str(e))