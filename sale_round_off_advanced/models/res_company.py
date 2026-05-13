from odoo import models, fields, api

class ResCompany(models.Model):
    _inherit = "res.company"

    round_off_global_enabled = fields.Boolean(string="Enable Sale Round Off")

    round_off_default_mode = fields.Selection([
        ("nearest", "Round to Nearest"),
        ("up", "Round Up"),
        ("down", "Round Down"),
        ("manual", "Manual Decimal Edit"),
    ], string="Default Round Off Mode")

    @api.onchange('round_off_global_enabled')
    def _onchange_round_off_global_enabled(self):
        """Reset default mode when enabling or disabling round-off."""
        if not self.round_off_global_enabled:
            self.round_off_default_mode = False
        else:
            # Always force default when enabling
            self.round_off_default_mode = "nearest"


    @api.onchange('round_off_default_mode')
    def _onchange_round_off_default_mode(self):
        """Ensure only valid behavior when changing mode."""
        if self.round_off_global_enabled:
            if self.round_off_default_mode != "nearest":
                self.round_off_default_mode = "nearest"
        else:
            self.round_off_default_mode = False
