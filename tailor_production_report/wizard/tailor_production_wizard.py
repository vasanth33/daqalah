from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime as dt
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side, Color
from openpyxl.utils import get_column_letter
import base64
from io import BytesIO


class TailorProductionWizard(models.TransientModel):
    _name = 'tailor.production.wizard'
    _description = 'Tailor Production Report Wizard'

    start_date = fields.Date(string='Start Date', required=True, default=fields.Date.today)
    end_date   = fields.Date(string='End Date',   required=True, default=fields.Date.today)
    report_file     = fields.Binary(string='Download Report', readonly=True)
    report_filename = fields.Char(string='Filename', readonly=True)

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for record in self:
            if record.start_date > record.end_date:
                raise ValidationError(_('Start Date cannot be later than End Date!'))

    @staticmethod
    def _thin():
        s = Side(style='thin')
        return Border(top=s, bottom=s, left=s, right=s)

    @staticmethod
    def _theme_fill(theme_idx, tint=0.0):
        c = Color(theme=theme_idx, tint=tint, type='theme')
        return PatternFill(patternType='solid', fgColor=c)

    @staticmethod
    def _rgb_fill(hex_rgb):
        return PatternFill(patternType='solid', fgColor=hex_rgb)

    def _cell(self, cell, value, *, bold=False, size=12, halign='center',
              fill=None, border=True, num_fmt=None):
        cell.value = value
        cell.font  = Font(bold=bold, size=size)
        cell.alignment = Alignment(horizontal=halign, vertical='center')
        if fill:
            cell.fill = fill
        if border:
            cell.border = self._thin()
        if num_fmt:
            cell.number_format = num_fmt

    def action_print_report(self):
        self.ensure_one()
        finished_lines = self.env['manufacturing.finished.line'].sudo().search([
            ('date', '>=', self.start_date),
            ('date', '<=', self.end_date),
        ])
        if not finished_lines:
            raise UserError(_('No data found for the selected date range.'))
        mo_with_finished = self.env['mrp.production'].sudo().search([
            ('finished_product_line_ids', '!=', False),
            ('date_finished', '>=', str(self.start_date)),
            ('date_finished', '<=', str(self.end_date) + ' 23:59:59'),
        ])
        if not mo_with_finished:
            mo_with_finished = self.env['mrp.production'].sudo().search([
                ('finished_product_line_ids', '!=', False),
                ('date_start', '>=', str(self.start_date)),
                ('date_start', '<=', str(self.end_date) + ' 23:59:59'),
            ])
        if not mo_with_finished:
            mo_with_finished = self.env['mrp.production'].sudo().search([
                ('finished_product_line_ids', '!=', False),
                ('date_planned_start', '>=', str(self.start_date)),
                ('date_planned_start', '<=', str(self.end_date) + ' 23:59:59'),
            ])
        product_rate = {}   # product_name → rate (float)
        product_obj  = {}   # product_name → product record (for display name)
        for line in finished_lines:
            product = (line.mo_id.product_id
                       if line.mo_id and line.mo_id.product_id else None)
            if not product:
                continue
            pname = product.name
            if pname not in product_rate:
                # Try to get rate from the line itself first
                rate = 0.0
                if hasattr(line, 'rate') and line.rate:
                    rate = line.rate
                elif hasattr(line, 'price_unit') and line.price_unit:
                    rate = line.price_unit
                elif hasattr(line.mo_id, 'tailor_rate') and line.mo_id.tailor_rate:
                    rate = line.mo_id.tailor_rate
                else:
                    # Use sales price (lst_price); fall back to standard_price
                    rate = product.lst_price or product.standard_price or 0.0
                product_rate[pname] = rate
                product_obj[pname]  = product
        for mo in mo_with_finished:
            if not mo.product_id:
                continue
            pname = mo.product_id.name
            if pname not in product_rate:
                rate = mo.product_id.lst_price or mo.product_id.standard_price or 0.0
                product_rate[pname] = rate
                product_obj[pname]  = mo.product_id
        products = sorted(product_rate.keys())
        num_products = len(products)
        FIRST_PROD_COL = 4                          # column D (1-based)
        LAST_PROD_COL  = FIRST_PROD_COL + num_products - 1
        TOTAL_PCS_COL  = LAST_PROD_COL + 1          # e.g. col N when 10 products
        TOTAL_AMT_COL  = LAST_PROD_COL + 2          # e.g. col O
        LAST_COL       = TOTAL_AMT_COL
        last_col_letter      = get_column_letter(LAST_COL)
        total_pcs_col_letter = get_column_letter(TOTAL_PCS_COL)
        total_amt_col_letter = get_column_letter(TOTAL_AMT_COL)
        first_prod_letter    = get_column_letter(FIRST_PROD_COL)
        last_prod_letter     = get_column_letter(LAST_PROD_COL)
        prod_col_idx = {pname: FIRST_PROD_COL + i for i, pname in enumerate(products)}
        tailor_data = {}   # tailor_name → { product_name: qty }
        for line in finished_lines:
            tailor_name = line.tailor_id.name if line.tailor_id else 'Unknown'
            if tailor_name not in tailor_data:
                tailor_data[tailor_name] = {p: 0.0 for p in products}
            product = (line.mo_id.product_id
                       if line.mo_id and line.mo_id.product_id else None)
            if product and product.name in tailor_data[tailor_name]:
                tailor_data[tailor_name][product.name] += line.quantity or 0.0
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.column_dimensions['A'].width = 5.33
        ws.column_dimensions['B'].width = 22.89
        ws.column_dimensions['C'].width = 10.0
        for i in range(num_products):
            ws.column_dimensions[get_column_letter(FIRST_PROD_COL + i)].width = 13.0
        ws.column_dimensions[total_pcs_col_letter].width = 8.0
        ws.column_dimensions[total_amt_col_letter].width = 20.0
        thin = self._thin()
        f_green      = self._rgb_fill('FFAFE1AF')               # title rows 1-2
        f_yellow_a3  = self._rgb_fill('FFFFFF00')               # A3 "Kandura Type"
        f_prod_hdr   = self._theme_fill(7, 0.5999938962981048)  # product name header row
        f_date_cell  = self._theme_fill(7, 0.0)                 # date merged cell
        f_row4_blue  = self._theme_fill(7, 0.0)                 # rate row
        ws.row_dimensions[1].height = 33
        ws.merge_cells(f'A1:{last_col_letter}1')
        self._cell(ws['A1'], 'DAQALAH MENS TAILORING',
                   bold=True, size=26, fill=f_green)
        ws.row_dimensions[2].height = 33
        ws.merge_cells(f'A2:{last_col_letter}2')
        sd = self.start_date.strftime('%d/%m/%Y')
        ed = self.end_date.strftime('%d/%m/%Y')
        self._cell(ws['A2'], f'{sd} TO  {ed} PCS WORK SALARY',
                   bold=True, size=22, fill=f_green)
        ws.row_dimensions[3].height = 45
        ws.merge_cells('A3:C3')
        self._cell(ws['A3'], 'Kandura Type', size=11, fill=f_yellow_a3)
        for pname, col_idx in prod_col_idx.items():
            self._cell(ws.cell(3, col_idx), pname, size=11, fill=f_prod_hdr)
        ws.row_dimensions[4].height = 15.6
        self._cell(ws['A4'], 'S/NO', bold=True, size=10, fill=f_row4_blue)
        self._cell(ws['B4'], 'NAME', bold=True, size=12, fill=f_row4_blue)
        self._cell(ws['C4'], 'ID',   bold=True, size=12, fill=f_row4_blue)
        for pname, col_idx in prod_col_idx.items():
            rate = product_rate[pname]
            rate_display = int(rate) if rate == int(rate) else rate
            self._cell(ws.cell(4, col_idx), rate_display,
                       bold=True, size=10, fill=f_row4_blue)
        self._cell(ws.cell(4, TOTAL_PCS_COL), 'Total',
                   bold=True, size=10, fill=f_row4_blue)
        self._cell(ws.cell(4, TOTAL_AMT_COL), 'TOTAL AMOUNT',
                   bold=True, size=12, fill=f_row4_blue)
        date_merge_start = f'{total_pcs_col_letter}3'
        date_merge_end   = f'{total_amt_col_letter}4'
        ws.merge_cells(f'{date_merge_start}:{date_merge_end}')
        c = ws[date_merge_start]
        c.value         = dt.combine(self.end_date, dt.min.time())
        c.number_format = 'MM/YY'
        c.font          = Font(bold=True, size=36)
        c.alignment     = Alignment(horizontal='center', vertical='center')
        c.fill          = f_date_cell
        c.border        = thin
        START_ROW   = 5
        sorted_tailors = sorted(tailor_data.items())
        num_tailors    = len(sorted_tailors)
        def _amount_formula(r):
            parts = []
            for pname, col_idx in prod_col_idx.items():
                rate = product_rate[pname]
                if rate:
                    parts.append(f'{get_column_letter(col_idx)}{r}*{rate}')
            return '=' + '+'.join(parts) if parts else '0'
        for idx, (tailor_name, data) in enumerate(sorted_tailors):
            r = START_ROW + idx
            ws.row_dimensions[r].height = 15.6
            self._cell(ws[f'A{r}'], idx + 1, size=12)
            ws[f'B{r}'].value     = tailor_name
            ws[f'B{r}'].font      = Font(size=12)
            ws[f'B{r}'].alignment = Alignment(horizontal='left', vertical='center')
            ws[f'B{r}'].border    = thin
            self._cell(ws[f'C{r}'], '', size=12)
            for pname, col_idx in prod_col_idx.items():
                qty = data.get(pname, 0.0)
                c = ws.cell(r, col_idx)
                c.value     = int(qty) if qty == int(qty) else qty
                c.font      = Font(size=12)
                c.alignment = Alignment(horizontal='center', vertical='center')
                c.border    = thin
            pcs_cell = ws.cell(r, TOTAL_PCS_COL)
            pcs_cell.value     = f'=SUM({first_prod_letter}{r}:{last_prod_letter}{r})'
            pcs_cell.font      = Font(size=12)
            pcs_cell.alignment = Alignment(horizontal='center', vertical='center')
            pcs_cell.border    = thin
            amt_cell = ws.cell(r, TOTAL_AMT_COL)
            amt_cell.value     = _amount_formula(r)
            amt_cell.font      = Font(bold=True, size=12)
            amt_cell.alignment = Alignment(horizontal='center', vertical='center')
            amt_cell.border    = thin
        LAST_DATA = START_ROW + num_tailors - 1
        TR = LAST_DATA + 1
        ws.row_dimensions[TR].height = 15.6
        ws.merge_cells(f'A{TR}:C{TR}')
        self._cell(ws[f'A{TR}'], 'TOTAL', bold=True, size=12)
        for pname, col_idx in prod_col_idx.items():
            cl = get_column_letter(col_idx)
            c  = ws.cell(TR, col_idx)
            c.value     = f'=SUM({cl}{START_ROW}:{cl}{LAST_DATA})'
            c.font      = Font(bold=True, size=12)
            c.alignment = Alignment(horizontal='center', vertical='center')
            c.border    = thin
        pcs_total = ws.cell(TR, TOTAL_PCS_COL)
        pcs_total.value     = f'=SUM({total_pcs_col_letter}{START_ROW}:{total_pcs_col_letter}{LAST_DATA})'
        pcs_total.font      = Font(bold=True, size=12)
        pcs_total.alignment = Alignment(horizontal='center', vertical='center')
        pcs_total.border    = thin
        amt_total = ws.cell(TR, TOTAL_AMT_COL)
        amt_total.value     = f'=SUM({total_amt_col_letter}{START_ROW}:{total_amt_col_letter}{LAST_DATA})'
        amt_total.font      = Font(bold=True, size=12)
        amt_total.alignment = Alignment(horizontal='center', vertical='center')
        amt_total.border    = thin
        FR = TR + 2
        ws.row_dimensions[FR].height = 15.6
        ws.merge_cells(f'A{FR}:D{FR}')
        ws[f'A{FR}'].value     = 'Prepared By :- '
        ws[f'A{FR}'].font      = Font(bold=True, size=11)
        ws[f'A{FR}'].alignment = Alignment(horizontal='center', vertical='center')
        ws.merge_cells(f'E{FR}:{get_column_letter(min(10, LAST_COL))}{FR}')
        ws[f'E{FR}'].value     = ' APPROVED BY:-…………………………...'
        ws[f'E{FR}'].font      = Font(bold=True, size=12)
        ws[f'E{FR}'].alignment = Alignment(horizontal='center', vertical='center')
        output = BytesIO()
        wb.save(output)
        output.seek(0)
        report_data = base64.b64encode(output.read())
        filename = f'Tailor_Production_{self.start_date}_{self.end_date}.xlsx'
        self.write({'report_file': report_data, 'report_filename': filename})
        return {
            'type': 'ir.actions.act_url',
            'url': (f'/web/content/tailor.production.wizard/'
                    f'{self.id}/report_file/{filename}?download=true'),
            'target': 'self',
        }