from odoo import models, fields, api


class ResCompany(models.Model):
    _inherit = "res.company"

    po_round_off_global_enabled = fields.Boolean(
        string="Enable Purchase Round Off",
        help="If enabled, users can apply round-off adjustments on purchase orders.",
    )
    po_round_off_default_mode = fields.Selection(
        [
            ("nearest", "Round to Nearest"),
            ("up", "Round Up"),
            ("down", "Round Down"),
            ("manual", "Manual Decimal Edit"),
        ],
        string="Default Round Off Mode",
        default="nearest",
    )
    po_round_off_product_id = fields.Many2one(
        "product.product",
        string="Round Off Product",
        help="Product used for round-off adjustment purchase order lines.",
    )

    @api.onchange("po_round_off_global_enabled")
    def _onchange_po_round_off_global_enabled(self):
        if not self.po_round_off_global_enabled:
            self.po_round_off_default_mode = False
        else:
            self.po_round_off_default_mode = "nearest"
