from odoo import models, fields


class PosOrder(models.Model):
    _inherit = "pos.order"

    salesperson_id = fields.Many2one("hr.employee", string="Salesperson")


class PosOrderReport(models.Model):
    _inherit = "report.pos.order"

    salesperson_id = fields.Many2one("hr.employee", string="Salesperson", readonly=True)

    def _select(self):
        res = super()._select()
        # core FROM uses alias 's' for pos_order
        res += ", s.salesperson_id as salesperson_id"
        return res



