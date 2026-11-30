# -*- coding: utf-8 -*-
from odoo import models, fields, _
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    product_state = fields.Selection(
        selection_add=[('paused', 'Paused')],
        ondelete={'paused': 'set null'},
    )

    def _is_refund_restricted(self):
        """Orders that are paused or cancelled: no money goes back by default."""
        return self.filtered(
            lambda o: o.product_state in ('paused', 'cancelled') or o.state == 'cancel')

    def _check_refund_allowed(self):
        """Only an administrator can refund a paused or cancelled order."""
        restricted = self.sudo()._is_refund_restricted()
        if restricted and not self.env.user.has_group('base.group_system'):
            raise UserError(_(
                "The order %s is paused or cancelled. No money is returned by default; "
                "only an administrator can issue a refund.",
                ", ".join(restricted.mapped('name'))))

    def action_cancel(self):
        # Cancelling a paused order needs the "MO Pause Access" toggle.
        if self.filtered(lambda o: o.product_state == 'paused'):
            self.env['mrp.production']._check_pause_access()
        return super().action_cancel()
