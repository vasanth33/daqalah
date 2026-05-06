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

    # ------------------------------------------------------------------ helpers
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
        """Write value + styling to a single (non-merged-stub) cell."""
        cell.value = value
        cell.font  = Font(bold=bold, size=size)
        cell.alignment = Alignment(horizontal=halign, vertical='center')
        if fill:
            cell.fill = fill
        if border:
            cell.border = self._thin()
        if num_fmt:
            cell.number_format = num_fmt

    # ------------------------------------------------------------------ main
    def action_print_report(self):
        self.ensure_one()

        # ---- fetch & group data ----------------------------------------
        finished_lines = self.env['manufacturing.finished.line'].sudo().search([
            ('date', '>=', self.start_date),
            ('date', '<=', self.end_date),
        ])
        if not finished_lines:
            raise UserError(_('No data found for the selected date range.'))

        PRODUCT_MAP = {
            'Emirate - Bhat': 'col_e',
            'Kuwaity - Bhat': 'col_i',
            'Emirate - S':    'col_h',
            'Kuwaity - S':    'col_l',
            'Emirate - M':    'col_g',
            'Kuwaity - M':    'col_k',
            'Emirate - L':    'col_f',
            'Kuwaity - L':    'col_j',
            'Omani - L':      'col_m',
        }
        KEYS = ['col_d','col_e','col_f','col_g','col_h',
                'col_i','col_j','col_k','col_l','col_m']

        tailor_data = {}
        for line in finished_lines:
            name = line.tailor_id.name if line.tailor_id else 'Unknown'
            if name not in tailor_data:
                tailor_data[name] = {k: 0.0 for k in KEYS}
            pname = (line.mo_id.product_id.name
                     if line.mo_id and line.mo_id.product_id else '')
            if pname in PRODUCT_MAP:
                tailor_data[name][PRODUCT_MAP[pname]] += line.quantity or 0.0

        # ---- build workbook from scratch --------------------------------
        wb = openpyxl.Workbook()
        ws = wb.active

        for col, w in [('A', 5.33), ('B', 22.89), ('C', 18.78), ('D', 14.78),
                       ('E', 11.66), ('F', 12.44), ('G', 14.66), ('H', 12.33),
                       ('I', 12.22), ('J', 13.11), ('K', 15.22), ('L', 12.89),
                       ('M', 11.0),  ('N', 7.22),  ('O', 19.89)]:
            ws.column_dimensions[col].width = w

        thin = self._thin()

        f_green       = self._rgb_fill('FFAFE1AF')                   # title rows 1-2
        f_yellow_a3   = self._rgb_fill('FFFFFF00')                   # A3 Kandura Type
        f_emirate_hdr = self._theme_fill(7, 0.5999938962981048)      # D3:H3 light blue
        f_kuwaiti_hdr = self._theme_fill(5, 0.5999938962981048)      # I3:M3 light purple
        f_date_cell   = self._theme_fill(7, 0.0)                     # N3:O4 dark blue
        f_row4_blue   = self._theme_fill(7, 0.0)                     # A4:H4, N4:O4
        f_row4_purple = self._theme_fill(5, 0.0)                     # I4:M4

        # ================================================================
        # ROW 1 – company title
        # ================================================================
        ws.row_dimensions[1].height = 33
        ws.merge_cells('A1:O1')
        self._cell(ws['A1'], 'DAQALAH MENS TAILORING',
                   bold=True, size=26, fill=f_green)

        # ================================================================
        # ROW 2 – date range subtitle
        # ================================================================
        ws.row_dimensions[2].height = 33
        ws.merge_cells('A2:O2')
        sd = self.start_date.strftime('%d/%m/%Y')
        ed = self.end_date.strftime('%d/%m/%Y')
        self._cell(ws['A2'], f'{sd} TO  {ed} PCS WORK SALARY',
                   bold=True, size=22, fill=f_green)

        # ================================================================
        # ROW 3 – category headers
        # ================================================================
        ws.row_dimensions[3].height = 45

        ws.merge_cells('A3:C3')
        self._cell(ws['A3'], 'Kandura Type', size=11, fill=f_yellow_a3)

        for i, lbl in enumerate(['Emirate Tathress', 'Emirate-Bath', 'Emirate-Large',
                                  'Emirate-Medium', 'Emirate-Small']):
            self._cell(ws.cell(3, 4 + i), lbl, size=11, fill=f_emirate_hdr)

        for i, lbl in enumerate(['Kuwaity-Bath', 'Kuwaity-Large', 'Kuwaity-Medium',
                                  'Kuwaity-Small', 'Omani']):
            self._cell(ws.cell(3, 9 + i), lbl, size=11, fill=f_kuwaiti_hdr)

        # ================================================================
        # ROW 4 – column sub-headers  (written BEFORE N3:O4 merge)
        # ================================================================
        ws.row_dimensions[4].height = 15.6

        self._cell(ws['A4'], 'S/NO', bold=True, size=10, fill=f_row4_blue)
        self._cell(ws['B4'], 'NAME', bold=True, size=12, fill=f_row4_blue)
        self._cell(ws['C4'], 'ID',   bold=True, size=12, fill=f_row4_blue)

        for col, rate, sz in [(4,30,12),(5,28,12),(6,26,10),(7,16,10),(8,14,10)]:
            self._cell(ws.cell(4, col), rate, bold=True, size=sz, fill=f_row4_blue)

        for col, rate in [(9,25),(10,23),(11,16),(12,14),(13,30)]:
            self._cell(ws.cell(4, col), rate, bold=True, size=10, fill=f_row4_purple)

        # N4/O4 set before merge (the N3:O4 merge will display N3 content spanning both rows)
        self._cell(ws['N4'], 'Total',        bold=True, size=10, fill=f_row4_blue)
        self._cell(ws['O4'], 'TOTAL AMOUNT', bold=True, size=12, fill=f_row4_blue)

        # N3:O4 date cell – merge AFTER row 4 cells are written
        ws.merge_cells('N3:O4')
        c = ws['N3']
        c.value         = dt.combine(self.end_date, dt.min.time())
        c.number_format = 'MM/YY'
        c.font          = Font(bold=True, size=36)
        c.alignment     = Alignment(horizontal='center', vertical='center')
        c.fill          = f_date_cell
        c.border        = thin

        # ================================================================
        # DATA ROWS  (row 5 onwards)
        # ================================================================
        START_ROW = 5
        sorted_tailors = sorted(tailor_data.items())
        num_tailors    = len(sorted_tailors)

        # column index → data key
        col_key_map = {
            4: 'col_d', 5: 'col_e', 6: 'col_f', 7: 'col_g', 8: 'col_h',
            9: 'col_i', 10: 'col_j', 11: 'col_k', 12: 'col_l', 13: 'col_m',
        }

        for idx, (tailor_name, data) in enumerate(sorted_tailors):
            r = START_ROW + idx
            ws.row_dimensions[r].height = 15.6

            # A – serial
            self._cell(ws[f'A{r}'], idx + 1, size=12)

            # B – name (left-aligned)
            ws[f'B{r}'].value     = tailor_name
            ws[f'B{r}'].font      = Font(size=12)
            ws[f'B{r}'].alignment = Alignment(horizontal='left', vertical='center')
            ws[f'B{r}'].border    = thin

            # C – ID (blank)
            self._cell(ws[f'C{r}'], '', size=12)

            # D-M – quantities
            for col_idx, key in col_key_map.items():
                qty = data[key]
                c = ws.cell(r, col_idx)
                c.value     = int(qty) if qty == int(qty) else qty
                c.font      = Font(size=12)
                c.alignment = Alignment(horizontal='center', vertical='center')
                c.border    = thin

            # N – total pieces formula
            self._cell(ws[f'N{r}'], f'=SUM(D{r}:M{r})', size=12)

            # O – total amount formula  =D*35+E*28+F*14+G*16+H*26+I*30+J*15+K*15+M*7+L*5
            self._cell(ws[f'O{r}'],
                       f'=D{r}*35+E{r}*28+F{r}*14+G{r}*16+H{r}*26'
                       f'+I{r}*30+J{r}*15+K{r}*15+M{r}*7+L{r}*5',
                       bold=True, size=12)

        # ================================================================
        # TOTAL ROW  (immediately after last data row)
        # ================================================================
        LAST_DATA = START_ROW + num_tailors - 1
        TR = LAST_DATA + 1
        ws.row_dimensions[TR].height = 15.6

        ws.merge_cells(f'A{TR}:C{TR}')
        self._cell(ws[f'A{TR}'], 'TOTAL', bold=True, size=12)

        for col_idx in range(4, 14):   # D-M
            cl = get_column_letter(col_idx)
            c = ws.cell(TR, col_idx)
            c.value     = f'=SUM({cl}{START_ROW}:{cl}{LAST_DATA})'
            c.font      = Font(bold=True, size=12)
            c.alignment = Alignment(horizontal='center', vertical='center')
            c.border    = thin

        self._cell(ws[f'N{TR}'], f'=SUM(N{START_ROW}:N{LAST_DATA})', bold=True, size=12)
        self._cell(ws[f'O{TR}'], f'=SUM(O{START_ROW}:O{LAST_DATA})', bold=True, size=12)

        # ================================================================
        # FOOTER  (2 rows below total row)
        # ================================================================
        FR = TR + 2
        ws.row_dimensions[FR].height = 15.6

        ws.merge_cells(f'A{FR}:D{FR}')
        ws[f'A{FR}'].value     = 'Prepared By :- '
        ws[f'A{FR}'].font      = Font(bold=True, size=11)
        ws[f'A{FR}'].alignment = Alignment(horizontal='center', vertical='center')

        ws.merge_cells(f'E{FR}:J{FR}')
        ws[f'E{FR}'].value     = ' APPROVED BY:-…………………………...'
        ws[f'E{FR}'].font      = Font(bold=True, size=12)
        ws[f'E{FR}'].alignment = Alignment(horizontal='center', vertical='center')

        # ================================================================
        # Save & return
        # ================================================================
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