
from math import ceil, floor
from odoo import models, fields, api, _
from odoo.exceptions import UserError

class SaleRoundOffWizard(models.TransientModel):
    _name = "sale.roundoff.wizard"
    _description = "Sale Round Off Wizard"

    sale_id = fields.Many2one("sale.order", string="Sale Order", required=True, readonly=True)
    mode = fields.Selection([
        ("nearest", "Round to Nearest"),
        ("up", "Round Up"),
        ("down", "Round Down"),
        ("manual", "Manual Decimal Edit"),
    ], string="Round Off Mode", required=True)
    base_amount_total = fields.Monetary(
        string="Base Total (Without Round Off)",
        currency_field="currency_id",
        readonly=True,
    )
    new_amount_total = fields.Monetary(
        string="Target Total",
        currency_field="currency_id",
        help="Final total you want after round off. In manual mode, you can edit decimals; "
             "do not change the integer part.",
    )
    currency_id = fields.Many2one(
        "res.currency",
        related="sale_id.currency_id",
        readonly=True,
    )

    @api.onchange("mode")
    def _onchange_mode(self):
        for wizard in self:
            if not wizard.base_amount_total:
                continue
            amount = wizard.base_amount_total
            if wizard.mode == "nearest":
                wizard.new_amount_total = round(amount)
            elif wizard.mode == "up":
                wizard.new_amount_total = float(ceil(amount))
            elif wizard.mode == "down":
                wizard.new_amount_total = float(floor(amount))
            elif wizard.mode == "manual":
                wizard.new_amount_total = amount

    @api.constrains("new_amount_total", "base_amount_total", "mode")
    def _check_manual_decimal_only(self):
        for wizard in self:
            if wizard.mode != "manual":
                continue
            if wizard.base_amount_total is None or wizard.new_amount_total is None:
                continue
            base_int = int(floor(wizard.base_amount_total))
            new_int = int(floor(wizard.new_amount_total))
            if base_int != new_int:
                raise UserError(_(
                    "In manual mode, you can only change the decimal part. The integer part (%s) must stay the same."
                ) % base_int)

    def action_apply_roundoff(self):
        self.ensure_one()
        sale = self.sale_id
        if sale.state != "draft":
            raise UserError(_("You can only apply round off on a draft quotation."))

        if not sale.round_off_enabled:
            # auto-enable if using the wizard
            sale.round_off_enabled = True

        sale.round_off_mode = self.mode
        target_total = self.new_amount_total or self.base_amount_total
        if target_total is None:
            raise UserError(_("Target total is not defined."))

        sale._apply_round_off_diff(target_total)
        return {"type": "ir.actions.act_window_close"}
