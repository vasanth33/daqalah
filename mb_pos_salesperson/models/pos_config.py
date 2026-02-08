from odoo import models, fields


class PosConfig(models.Model):
    _inherit = "pos.config"

    pos_salesperson_id = fields.Many2many(
        comodel_name="hr.employee",
        string="Salesperson",
        domain="[('is_sales_person', '=', True)]",
        help="Employee to use as salesperson for orders created in this POS.",
    )

    def _get_pos_extra_data_fields(self):
        """Ensure pos_salesperson_id is loaded in POS session"""
        res = super()._get_pos_extra_data_fields()
        res.append('pos_salesperson_id')
        return res


