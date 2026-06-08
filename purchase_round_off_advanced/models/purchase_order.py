from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    round_off_enabled = fields.Boolean(
        string="Enable Round Off",
        help="Allow applying a round-off adjustment on this order.",
        default=lambda self: self.env.company.po_round_off_global_enabled,
    )
    round_off_mode = fields.Selection(
        [
            ("nearest", "Round to Nearest"),
            ("up", "Round Up"),
            ("down", "Round Down"),
            ("manual", "Manual Decimal Edit"),
        ],
        string="Round Off Mode",
        default=lambda self: self.env.company.po_round_off_default_mode,
    )
    round_off_amount = fields.Monetary(
        string="Round Off Amount",
        currency_field="currency_id",
        compute="_compute_round_off_amount",
        store=True,
        readonly=True,
    )
    round_off_line_id = fields.Many2one(
        "purchase.order.line",
        string="Round Off Line",
        readonly=True,
        copy=False,
    )

    @api.depends("order_line.price_total", "round_off_line_id")
    def _compute_round_off_amount(self):
        for order in self:
            line = order.round_off_line_id
            if line and line in order.order_line:
                order.round_off_amount = line.price_total
            else:
                order.round_off_amount = 0.0

    def _get_base_total_for_round_off(self):
        """Return the order total excluding any existing round-off line."""
        self.ensure_one()
        total = self.amount_total
        line = self.round_off_line_id
        if line and line in self.order_line:
            total -= line.price_total
        return total

    def action_open_roundoff_wizard(self):
        self.ensure_one()
        if not self.env.company.po_round_off_global_enabled:
            raise UserError(_("Round off is not enabled in purchase settings."))
        if self.state not in ("draft", "sent"):
            raise UserError(
                _("You can only apply round off on a draft or sent purchase order.")
            )
        base_total = self._get_base_total_for_round_off()
        return {
            "name": _("Apply Round Off"),
            "type": "ir.actions.act_window",
            "res_model": "purchase.roundoff.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_purchase_id": self.id,
                "default_mode": self.round_off_mode
                or self.env.company.po_round_off_default_mode,
                "default_base_amount_total": base_total,
                "default_new_amount_total": base_total,
            },
        }

    def _get_round_off_product(self):
        self.ensure_one()
        company = self.env.company
        Product = self.env["product.product"]
        if company.po_round_off_product_id:
            return company.po_round_off_product_id

        product = Product.search(
            [("name", "=", "Purchase Round Off Adjustment")], limit=1
        )
        if not product:
            product = Product.create(
                {
                    "name": "Purchase Round Off Adjustment",
                    "type": "service",
                    "list_price": 0.0,
                    "taxes_id": False,
                }
            )
        company.po_round_off_product_id = product.id
        return product

    def _apply_round_off_diff(self, target_total):
        """Create or update the round-off line to reach the given target_total."""
        self.ensure_one()
        base_total = self._get_base_total_for_round_off()
        diff = target_total - base_total

        if abs(diff) < 0.000001:
            if self.round_off_line_id and self.round_off_line_id in self.order_line:
                self.order_line = [(2, self.round_off_line_id.id, False)]
                self.round_off_line_id = False
            return

        product = self._get_round_off_product()

        if self.round_off_line_id and self.round_off_line_id in self.order_line:
            self.round_off_line_id.write(
                {
                    "product_id": product.id,
                    "name": product.display_name or _("Purchase Round Off Adjustment"),
                    "price_unit": diff,
                    "product_qty": 1.0,
                    "taxes_id": [(5, 0, 0)],
                }
            )
        else:
            line_vals = {
                "order_id": self.id,
                "product_id": product.id,
                "name": product.display_name or _("Purchase Round Off Adjustment"),
                "product_qty": 1.0,
                "price_unit": diff,
                "taxes_id": [(5, 0, 0)],
                "date_planned": self.date_order or fields.Datetime.now(),
                "product_uom": product.uom_id.id,
            }
            line = self.env["purchase.order.line"].create(line_vals)
            self.round_off_line_id = line.id
