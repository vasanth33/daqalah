# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from datetime import date
import io
import base64
from odoo.exceptions import UserError

# Note: The module uses xlsxwriter and reportlab in runtime exports.
# Make sure the server environment has these libraries installed if you plan to run exports on the server.

try:
    import xlsxwriter
except Exception:
    xlsxwriter = None

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
except Exception:
    A4 = None
    canvas = None


class StockInventoryAgingLine(models.TransientModel):
    _name = "stock.inventory.aging.line"
    _description = "Inventory Aging Line"

    wizard_id = fields.Many2one("stock.inventory.aging.wizard", string="Wizard")
    product_id = fields.Many2one("product.product", string="Product")
    location_id = fields.Many2one("stock.location", string="Location")
    qty_available = fields.Float(string="Available Qty")
    cost_price = fields.Float(string="Cost")
    total_value = fields.Float(string="Total Value")

    age_0_30_qty = fields.Float(string="0-30 Qty")
    age_0_30_val = fields.Float(string="0-30 Value")

    age_30_60_qty = fields.Float(string="30-60 Qty")
    age_30_60_val = fields.Float(string="30-60 Value")

    age_60_90_qty = fields.Float(string="60-90 Qty")
    age_60_90_val = fields.Float(string="60-90 Value")

    age_90_plus_qty = fields.Float(string="90+ Qty")
    age_90_plus_val = fields.Float(string="90+ Value")


class StockInventoryAgingReport(models.TransientModel):
    _name = "stock.inventory.aging.wizard"
    _description = "Inventory Aging Report Wizard"

    company_id = fields.Many2one("res.company", string="Company", required=True, default=lambda self: self.env.company)
    location_id = fields.Many2one("stock.location", string="Location")
    product_ids = fields.Many2many("product.product", string="Products")

    line_ids = fields.One2many("stock.inventory.aging.line", "wizard_id", string="Lines")
    file_data = fields.Binary("File")
    file_name = fields.Char("File Name")

    def _get_quants_domain(self):
        domain = []
        # Stock quants do not have a direct company field; filter by location's company if possible
        if self.company_id:
            # Keep domain empty here; rely on location/company consistency in Odoo configuration
            pass
        if self.location_id:
            domain.append(('location_id', '=', self.location_id.id))
        if self.product_ids:
            domain.append(('product_id', 'in', self.product_ids.ids))
        return domain

    def action_calculate(self):
        # Remove existing lines
        self.line_ids.unlink()
        domain = self._get_quants_domain()
        quants = self.env['stock.quant'].search(domain)
        today = date.today()
        lines = []
        for quant in quants:
            if quant.quantity <= 0:
                continue
            last_move = self.env['stock.move'].search([
                ('product_id', '=', quant.product_id.id),
                ('location_dest_id', '=', quant.location_id.id),
                ('state', '=', 'done'),
            ], order='date desc', limit=1)
            age_days = (today - last_move.date.date()).days if last_move and last_move.date else 0
            cost_price = quant.product_id.list_price or 0.0
            total_value = quant.quantity * cost_price

            bucket = {
                '0_30_qty': 0, '0_30_val': 0.0,
                '30_60_qty': 0, '30_60_val': 0.0,
                '60_90_qty': 0, '60_90_val': 0.0,
                '90_plus_qty': 0, '90_plus_val': 0.0,
            }

            if age_days <= 30:
                bucket['0_30_qty'] = quant.quantity
                bucket['0_30_val'] = total_value
            elif 30 < age_days <= 60:
                bucket['30_60_qty'] = quant.quantity
                bucket['30_60_val'] = total_value
            elif 60 < age_days <= 90:
                bucket['60_90_qty'] = quant.quantity
                bucket['60_90_val'] = total_value
            else:
                bucket['90_plus_qty'] = quant.quantity
                bucket['90_plus_val'] = total_value

            lines.append((0, 0, {
                'product_id': quant.product_id.id,
                'location_id': quant.location_id.id,
                'qty_available': quant.quantity,
                'cost_price': cost_price,
                'total_value': total_value,
                'age_0_30_qty': bucket['0_30_qty'],
                'age_0_30_val': bucket['0_30_val'],
                'age_30_60_qty': bucket['30_60_qty'],
                'age_30_60_val': bucket['30_60_val'],
                'age_60_90_qty': bucket['60_90_qty'],
                'age_60_90_val': bucket['60_90_val'],
                'age_90_plus_qty': bucket['90_plus_qty'],
                'age_90_plus_val': bucket['90_plus_val'],
            }))
        self.write({'line_ids': lines})
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.inventory.aging.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }

    def action_export_pdf(self):
        if not self.line_ids:
            raise UserError(_("No data to export. Please generate the report first."))
        if canvas is None or A4 is None:
            raise UserError(_("PDF export requires reportlab on the server (python -m pip install reportlab)."))

        buffer = io.BytesIO()
        p = canvas.Canvas(buffer, pagesize=A4)
        width, height = A4

        y = height - 50
        p.setFont("Helvetica-Bold", 14)
        p.drawString(200, y, "Inventory Aging Report")
        y -= 30
        p.setFont("Helvetica", 9)
        headers = ["Product", "Location", "Qty", "Cost", "Value",
                   "0-30 Qty", "0-30 Val", "30-60 Qty", "30-60 Val",
                   "60-90 Qty", "60-90 Val", "90+ Qty", "90+ Val"]
        x_positions = [20, 130, 230, 280, 330, 380, 430, 490, 540, 600, 650, 710, 760]

        for i, h in enumerate(headers):
            p.drawString(x_positions[i], y, h)

        y -= 15
        for line in self.line_ids:
            if y < 80:
                p.showPage()
                y = height - 50
            values = [
                (line.product_id.display_name or "")[:25],
                (line.location_id.display_name or "")[:20],
                str(round(line.qty_available, 3)),
                f"{line.cost_price:.2f}",
                f"{line.total_value:.2f}",
                str(round(line.age_0_30_qty, 3)),
                f"{line.age_0_30_val:.2f}",
                str(round(line.age_30_60_qty, 3)),
                f"{line.age_30_60_val:.2f}",
                str(round(line.age_60_90_qty, 3)),
                f"{line.age_60_90_val:.2f}",
                str(round(line.age_90_plus_qty, 3)),
                f"{line.age_90_plus_val:.2f}",
            ]
            for i, v in enumerate(values):
                p.drawString(x_positions[i], y, v)
            y -= 12

        # Totals
        totals = {
            'qty': sum(l.qty_available for l in self.line_ids),
            'val': sum(l.total_value for l in self.line_ids),
            '0_30_qty': sum(l.age_0_30_qty for l in self.line_ids),
            '0_30_val': sum(l.age_0_30_val for l in self.line_ids),
            '30_60_qty': sum(l.age_30_60_qty for l in self.line_ids),
            '30_60_val': sum(l.age_30_60_val for l in self.line_ids),
            '60_90_qty': sum(l.age_60_90_qty for l in self.line_ids),
            '60_90_val': sum(l.age_60_90_val for l in self.line_ids),
            '90_plus_qty': sum(l.age_90_plus_qty for l in self.line_ids),
            '90_plus_val': sum(l.age_90_plus_val for l in self.line_ids),
        }

        if y < 120:
            p.showPage()
            y = height - 50
        y -= 10
        p.setFont("Helvetica-Bold", 10)
        p.drawString(20, y, "TOTAL")
        p.drawString(230, y, str(round(totals['qty'], 3)))
        p.drawString(280, y, f"{totals['val']:.2f}")
        p.drawString(380, y, str(round(totals['0_30_qty'], 3)))
        p.drawString(430, y, f"{totals['0_30_val']:.2f}")
        p.drawString(490, y, str(round(totals['30_60_qty'], 3)))
        p.drawString(540, y, f"{totals['30_60_val']:.2f}")
        p.drawString(600, y, str(round(totals['60_90_qty'], 3)))
        p.drawString(650, y, f"{totals['60_90_val']:.2f}")
        p.drawString(710, y, str(round(totals['90_plus_qty'], 3)))
        p.drawString(760, y, f"{totals['90_plus_val']:.2f}")

        p.save()
        buffer.seek(0)
        pdf_data = buffer.getvalue()
        buffer.close()

        self.file_data = base64.b64encode(pdf_data)
        self.file_name = "inventory_aging_report.pdf"

        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/?model={self._name}&id={self.id}&field=file_data&filename_field=file_name&download=true",
            "target": "self",
        }

    def action_export_excel(self):
        if not self.line_ids:
            raise UserError(_("No data to export. Please generate the report first."))
        if xlsxwriter is None:
            raise UserError(_("Excel export requires xlsxwriter on the server (python -m pip install XlsxWriter)."))

        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer)
        sheet = workbook.add_worksheet("Aging Report")

        bold = workbook.add_format({'bold': True})
        money = workbook.add_format({'num_format': '#,##0.00'})

        headers = ["Product", "Location", "Qty", "Cost", "Value",
                   "0-30 Qty", "0-30 Val", "30-60 Qty", "30-60 Val",
                   "60-90 Qty", "60-90 Val", "90+ Qty", "90+ Val"]
        for col, header in enumerate(headers):
            sheet.write(0, col, header, bold)

        row = 1
        tot_qty_available = 0.0
        tot_cost_price = 0.0 
        tot_total_value = 0.0
        tot_age_0_30_qty = 0.0
        tot_age_0_30_val = 0.0
        tot_age_30_60_qty = 0.0
        tot_age_30_60_val = 0.0
        tot_age_60_90_qty = 0.0
        tot_age_60_90_val = 0.0
        tot_age_90_plus_qty = 0.0
        tot_age_90_plus_val = 0.0
        for line in self.line_ids:
            sheet.write(row, 0, line.product_id.display_name or "")
            sheet.write(row, 1, line.location_id.display_name or "")
            sheet.write_number(row, 2, float(line.qty_available or 0.0))
            tot_qty_available += float(line.qty_available or 0.0)
            sheet.write_number(row, 3, float(line.cost_price or 0.0))
            tot_cost_price += float(line.cost_price or 0.0)
            sheet.write_number(row, 4, float(line.total_value or 0.0), money)
            tot_total_value += float(line.total_value or 0.0)
            sheet.write_number(row, 5, float(line.age_0_30_qty or 0.0))
            tot_age_0_30_qty += float(line.age_0_30_qty or 0.0)
            sheet.write_number(row, 6, float(line.age_0_30_val or 0.0), money)
            tot_age_0_30_val += float(line.age_0_30_val or 0.0)
            sheet.write_number(row, 7, float(line.age_30_60_qty or 0.0))
            tot_age_30_60_qty += float(line.age_30_60_qty or 0.0)
            sheet.write_number(row, 8, float(line.age_30_60_val or 0.0), money)
            tot_age_30_60_val += float(line.age_30_60_val or 0.0)
            sheet.write_number(row, 9, float(line.age_60_90_qty or 0.0))
            tot_age_60_90_qty += float(line.age_60_90_qty or 0.0)
            sheet.write_number(row, 10, float(line.age_60_90_val or 0.0), money)
            tot_age_60_90_val += float(line.age_60_90_val or 0.0)
            sheet.write_number(row, 11, float(line.age_90_plus_qty or 0.0))
            tot_age_90_plus_qty += float(line.age_90_plus_qty or 0.0)
            sheet.write_number(row, 12, float(line.age_90_plus_val or 0.0), money)
            tot_age_90_plus_val += float(line.age_90_plus_val or 0.0)
            row += 1

        # Totals row
        bold_tot = workbook.add_format({'bold': True, 'bg_color': '#D9D9D9'})
        sheet.write(row, 0, "TOTAL", bold_tot)
        sheet.write_number(row, 2, tot_qty_available, bold_tot)
        sheet.write_number(row, 4, tot_total_value, bold_tot)
        sheet.write_number(row, 5, tot_age_0_30_qty, bold_tot)
        sheet.write_number(row, 6, tot_age_0_30_val, bold_tot)
        sheet.write_number(row, 7, tot_age_30_60_qty, bold_tot)
        sheet.write_number(row, 8, tot_age_30_60_val, bold_tot)
        sheet.write_number(row, 9, tot_age_60_90_qty, bold_tot)
        sheet.write_number(row, 10, tot_age_60_90_val, bold_tot)
        sheet.write_number(row, 11, tot_age_90_plus_qty, bold_tot)
        sheet.write_number(row, 12, tot_age_90_plus_val, bold_tot)

        workbook.close()
        buffer.seek(0)
        xls_data = buffer.getvalue()
        buffer.close()

        self.file_data = base64.b64encode(xls_data)
        self.file_name = "inventory_aging_report.xlsx"

        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/?model={self._name}&id={self.id}&field=file_data&filename_field=file_name&download=true",
            "target": "self",
        }
