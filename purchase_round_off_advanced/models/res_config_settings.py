from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    po_round_off_global_enabled = fields.Boolean(
        related="company_id.po_round_off_global_enabled",
        readonly=False,
    )
    po_round_off_default_mode = fields.Selection(
        [
            ("nearest", "Round to Nearest"),
            ("up", "Round Up"),
            ("down", "Round Down"),
            ("manual", "Manual Decimal Edit"),
        ],
        related="company_id.po_round_off_default_mode",
        readonly=False,
    )
