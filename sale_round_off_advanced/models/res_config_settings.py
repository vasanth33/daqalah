from odoo import models, fields

class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    round_off_global_enabled = fields.Boolean(
        related="company_id.round_off_global_enabled",
        readonly=False
    )

    round_off_default_mode = fields.Selection([
        ("nearest", "Round to Nearest"),
        ("up", "Round Up"),
        ("down", "Round Down"),
        ("manual", "Manual Decimal Edit"),
    ], related="company_id.round_off_default_mode", readonly=False)

