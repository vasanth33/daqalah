# -*- coding: utf-8 -*-
from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _get_related_sale_orders(self):
        """Sale orders an invoice or credit note belongs to."""
        orders = self.env['sale.order']
        for move in self.sudo():
            move_orders = move.line_ids.sale_line_ids.order_id
            if not move_orders and move.reversed_entry_id:
                move_orders = move.reversed_entry_id.line_ids.sale_line_ids.order_id
            if not move_orders and move.invoice_origin:
                names = [name.strip() for name in move.invoice_origin.split(',')]
                move_orders = self.env['sale.order'].sudo().search([('name', 'in', names)])
            orders |= move_orders
        return orders

    def _reverse_moves(self, default_values_list=None, cancel=False):
        # Credit note (refund) of a paused or cancelled order: administrator only.
        self.filtered(lambda m: m.move_type == 'out_invoice')._get_related_sale_orders()._check_refund_allowed()
        return super()._reverse_moves(default_values_list=default_values_list, cancel=cancel)


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def action_post(self):
        # Refund payment of a paused or cancelled order: administrator only.
        for payment in self.filtered(
                lambda p: p.payment_type == 'outbound' and p.partner_type == 'customer'):
            orders = payment.sale_order_id
            orders |= payment.reconciled_invoice_ids._get_related_sale_orders()
            orders._check_refund_allowed()
        return super().action_post()

    def _check_receipt_change_allowed(self):
        """Taking back money already received (reset to draft, cancel) on a
        paused or cancelled order: administrator only."""
        for payment in self.filtered(
                lambda p: p.payment_type == 'inbound' and p.partner_type == 'customer'):
            orders = payment.sale_order_id
            orders |= payment.reconciled_invoice_ids._get_related_sale_orders()
            orders._check_refund_allowed()

    def action_draft(self):
        self._check_receipt_change_allowed()
        return super().action_draft()

    def action_cancel(self):
        self._check_receipt_change_allowed()
        return super().action_cancel()


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def _create_payments(self):
        # Paying out a credit note of a paused or cancelled order: administrator only.
        for wizard in self:
            if wizard.payment_type == 'outbound' and wizard.partner_type == 'customer':
                wizard.line_ids.move_id._get_related_sale_orders()._check_refund_allowed()
        return super()._create_payments()


class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    def unlink(self):
        # Unreconciling a customer payment from its invoice (the "Remove" link
        # on the invoice, "Unreconcile", reset payment to draft) gives the money
        # back by the back door. Paused or cancelled order: administrator only.
        for partial in self:
            lines = partial.debit_move_id | partial.credit_move_id
            payments = lines.payment_id.filtered(
                lambda p: p.payment_type == 'inbound' and p.partner_type == 'customer')
            invoices = lines.move_id.filtered(lambda m: m.move_type == 'out_invoice')
            if payments and invoices:
                orders = invoices._get_related_sale_orders() | payments.sale_order_id
                orders._check_refund_allowed()
        return super().unlink()
