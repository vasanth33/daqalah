# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # ---- Two-step manual transfer between companies ----
    # Sender validates the transfer: the stock leaves the sender and sits in the
    # "Inter-company transit" location. A receipt is created for the receiving
    # company. The receiver validates the receipt to accept the transfer.
    codeox_receipt_id = fields.Many2one(
        'stock.picking', string='Receipt', copy=False, readonly=True,
        help="Receipt created for the receiving company when this transfer was sent.")
    codeox_source_id = fields.Many2one(
        'stock.picking', string='Sent Transfer', copy=False, readonly=True,
        help="The transfer that sent this receipt.")
    codeox_is_receipt = fields.Boolean(string='Transfer Receipt', copy=False, readonly=True)
    codeox_final_location_id = fields.Many2one(
        'stock.location', string='Final Destination', copy=False, readonly=True,
        check_company=False)
    codeox_sale_id = fields.Many2one(
        'sale.order', string='Sale Order', copy=False, readonly=True, check_company=False,
        help="Sale order of the garment, for a factory transfer and its receipt.")
    codeox_bill_number = fields.Char(
        string='Bill Number', related='codeox_sale_id.bill_number_full')
    codeox_short_note = fields.Text(
        string='Reason (short quantity)', copy=False, readonly=True,
        help="Why less than the sent quantity was received.")
    codeox_transfer_status = fields.Selection(
        [('waiting', 'Waiting for the receiver'),
         ('partial', 'Partly received - the rest is still in transit'),
         ('received', 'Received')],
        string='Transfer Status', compute='_compute_codeox_transfer_status')
    codeox_short_info = fields.Text(
        string='Why not all received', compute='_compute_codeox_short_info')

    def _codeox_chain(self):
        """(sender transfer, all its receipts: the first one and its backorders)."""
        self.ensure_one()
        sender = self.codeox_source_id if self.codeox_is_receipt else self
        receipts = self.env['stock.picking']
        if sender:
            receipts = sender.codeox_receipt_id | self.sudo().search(
                [('codeox_source_id', '=', sender.id)])
        return sender, receipts.sudo()

    def _compute_codeox_transfer_status(self):
        for picking in self:
            status = False
            if picking.codeox_receipt_id or picking.codeox_is_receipt:
                sender, receipts = picking._codeox_chain()
                live = receipts.filtered(lambda r: r.state != 'cancel')
                done = live.filtered(lambda r: r.state == 'done')
                open_ = live - done
                if picking.codeox_is_receipt and picking.state != 'done':
                    status = 'waiting' if not done else 'partial'
                elif open_:
                    status = 'partial' if done else 'waiting'
                else:
                    status = 'received'
            picking.codeox_transfer_status = status

    def _compute_codeox_short_info(self):
        for picking in self:
            info = False
            if picking.codeox_receipt_id or picking.codeox_is_receipt:
                sender, receipts = picking._codeox_chain()
                notes = ["%s: %s" % (r.name, r.codeox_short_note)
                         for r in receipts.sorted('id')
                         if r.codeox_short_note and r.state == 'done']
                info = "\n".join(notes)
            picking.codeox_short_info = info

    def _is_manual_company_transfer(self):
        """Internal transfer whose source and destination are in two different
        companies and that must be accepted by the receiver:
        - a manual transfer (factory <-> branch, branch <-> branch), or
        - the factory transfer of a sale order (is_factory), factory -> branch.
        The store delivery to the customer (is_store) is not concerned."""
        self.ensure_one()
        src, dst = self.location_id.company_id, self.location_dest_id.company_id
        common = bool(
            self.picking_type_code == 'internal'
            and not self.codeox_is_receipt
            and not self.codeox_receipt_id
            and not self.is_store
            and src and dst and src != dst
            and self.location_dest_id.usage == 'internal')
        manual = not self.sale_id and not self.is_factory
        factory = bool(self.is_factory and self.sale_id)
        return common and (manual or factory)

    def _get_transit_location(self):
        location = self.env.ref('stock.stock_location_inter_company', raise_if_not_found=False)
        if not location:
            location = self.env['stock.location'].sudo().search(
                [('usage', '=', 'transit'), ('company_id', '=', False)], limit=1)
        if not location:
            raise UserError(_("The Inter-company transit location is missing."))
        return location.sudo()

    def _codeox_split_unsent(self):
        """Bug fix: the old module forces every line to the full demand on
        validation (demand 5, user types 3 -> 5 is sent). When a line has a
        quantity between 0 and the demand, only that quantity is validated and
        the rest stays in a backorder. A line with quantity 0 keeps the old
        behaviour (forced to the demand)."""
        self.ensure_one()
        moves = self.move_ids.filtered(
            lambda m: m.state not in ('draft', 'done', 'cancel')
            and 0 < m.quantity < m.product_uom_qty)
        if not moves:
            return self.browse()
        vals = []
        for move in moves:
            rest = move.product_uom._compute_quantity(
                move.product_uom_qty - move.quantity, move.product_id.uom_id)
            vals += move._split(rest)
        new_moves = self.env['stock.move'].create(vals)
        new_moves._action_confirm(merge=False)
        backorder = self._create_backorder(backorder_moves=new_moves)
        self.message_post(body=_(
            "Only part of the demand is validated. The rest stays in %s.",
            backorder.name or _("a backorder")))
        return backorder

    def _send_to_transit(self):
        """Step 1 (before the sender validates): the stock goes to transit."""
        self.ensure_one()
        transit = self._get_transit_location()
        final_location = self.location_dest_id
        self.sudo().write({
            'codeox_final_location_id': final_location.id,
            'location_dest_id': transit.id,
        })
        self.move_ids.sudo().write({'location_dest_id': transit.id})
        self.move_line_ids.sudo().write({'location_dest_id': transit.id})

    def _create_transfer_receipt(self):
        """Step 2 (after the sender validated): create the receipt for the
        receiving company. Created once only."""
        self.ensure_one()
        if self.codeox_receipt_id:
            return self.codeox_receipt_id
        final_location = self.codeox_final_location_id.sudo()
        company = final_location.company_id
        picking_type = self.env['stock.picking.type'].sudo().search([
            ('company_id', '=', company.id), ('code', '=', 'incoming'),
            ('warehouse_id.company_id', '=', company.id), ('active', '=', True),
        ], limit=1)
        if not picking_type:
            raise UserError(_("Company %s has no Receipts operation type.", company.name))
        transit = self._get_transit_location()
        moves = []
        for move in self.move_ids.sudo().filtered(lambda m: m.state == 'done'):
            moves.append((0, 0, {
                'name': move.name or move.product_id.display_name,
                'product_id': move.product_id.id,
                'product_uom': move.product_uom.id,
                'product_uom_qty': move.quantity,
                'location_id': transit.id,
                'location_dest_id': final_location.id,
                'company_id': company.id,
                'picking_type_id': picking_type.id,
            }))
        if not moves:
            return self.browse()
        receipt = self.env['stock.picking'].sudo().with_company(company).create({
            'picking_type_id': picking_type.id,
            'company_id': company.id,
            'location_id': transit.id,
            'location_dest_id': final_location.id,
            'origin': self.origin if self.is_factory else self.name,
            'partner_id': self.partner_id.id if self.is_factory else False,
            'scheduled_date': self.scheduled_date,
            'codeox_sale_id': self.sale_id.id if self.is_factory else False,
            'codeox_is_receipt': True,
            'codeox_source_id': self.id,
            'codeox_final_location_id': final_location.id,
            'move_ids': moves,
        })
        receipt.action_confirm()
        receipt.action_assign()
        self.sudo().codeox_receipt_id = receipt.id
        self.sudo().message_post(body=_(
            "Sent. The stock is in transit. Receipt %(receipt)s was created for %(company)s; "
            "they must validate it to accept the transfer.",
            receipt=receipt.name, company=company.name))
        receipt.message_post(body=_(
            "Transfer %(transfer)s was sent by %(user)s. Validate this receipt to accept it.",
            transfer=self.name, user=self.env.user.name))
        return receipt

    def _open_short_wizard(self):
        self.ensure_one()
        return {
            'name': _('Why is it short?'),
            'type': 'ir.actions.act_window',
            'res_model': 'codeox.receipt.short.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_picking_id': self.id},
        }

    def _codeox_short_lines(self):
        """Lines of an open receipt where less than the sent quantity is set."""
        self.ensure_one()
        moves = self.move_ids.sudo().filtered(lambda m: m.state not in ('done', 'cancel'))
        return moves.filtered(lambda m: m.quantity < m.product_uom_qty)

    def _codeox_garment_received(self, products):
        """The branch accepted the factory transfer of a garment: it is now in
        the store (this is what the old flow did when the factory validated)."""
        self.ensure_one()
        sale = self.codeox_sale_id.sudo()
        if not sale:
            return
        Finished = self.env['manufacturing.finished.line'].sudo()
        lines = Finished.search([
            ('sale_order_id', '=', sale.id), ('state', '!=', 'delivered'),
            ('product_id', 'in', products.ids)])
        lines.write({'state': 'in_store'})
        remaining = Finished.search([
            ('sale_order_id', '=', sale.id), ('state', 'not in', ('in_store', 'delivered'))])
        if not remaining and sale.product_state in ('in_transit', 'in_store', False):
            sale.write({'product_state': 'in_store'})
        for mo in self.env['mrp.production'].sudo().search(
                [('sale_id', '=', sale.id), ('state', '=', 'in_transit')]):
            mo.write({'state': 'done'})

    def _accept_transfer(self):
        """Receiver validates the receipt: the stock enters the final location."""
        for picking in self:
            if picking.state == 'done':
                continue
            if picking.state == 'cancel':
                raise UserError(_("The receipt %s is cancelled.", picking.name))
            if picking.company_id not in self.env.user.company_ids and not self.env.is_superuser():
                raise UserError(_(
                    "Only %s can accept this transfer.", picking.company_id.name))
            if picking.state == 'draft':
                picking.action_confirm()
            # The goods must really be in transit for this receipt and the
            # receiver must have set a quantity. Otherwise it is a duplicate,
            # was already received, or nothing was entered; accepting it would
            # create stock out of nothing (or take the full quantity).
            if picking.sudo().state != 'assigned':
                raise UserError(_(
                    "%s cannot be accepted: the goods are not available in transit "
                    "(duplicate or already received), or no quantity is set. "
                    "Set the quantity you received, or ask an administrator.",
                    picking.name))
            moves = picking.move_ids.sudo().filtered(lambda m: m.state not in ('done', 'cancel'))
            for move in moves:
                if move.quantity > move.product_uom_qty:
                    raise UserError(_(
                        "You cannot receive more than was sent (%(product)s: sent %(sent)s, "
                        "received %(received)s).",
                        product=move.product_id.display_name,
                        sent=move.product_uom_qty, received=move.quantity))
            received = moves.filtered(lambda m: m.quantity > 0)
            if not received:
                raise UserError(_(
                    "Nothing to receive on %s. Set the quantity you received.", picking.name))
            short_moves = picking._codeox_short_lines()
            note = (self.env.context.get('codeox_short_note') or '').strip()
            if short_moves and not note:
                raise UserError(_(
                    "Less than the sent quantity is set on %s. Write why it is short.",
                    picking.name))
            received.write({'picked': True})
            if short_moves:
                picking.sudo().write({'codeox_short_note': note})
            # A quantity lower than sent: Odoo splits the rest into a backorder
            # receipt; those goods stay in transit until they are received.
            picking.sudo()._action_done()
            if short_moves:
                backorder = self.sudo().search([('backorder_id', '=', picking.id)], limit=1)
                picking.message_post(body=_(
                    "Partly received. Reason: %(note)s. The rest is still in transit in %(backorder)s.",
                    note=note, backorder=backorder.name or _("a backorder")))
                if picking.codeox_source_id:
                    picking.codeox_source_id.sudo().message_post(body=_(
                        "%(receipt)s was only partly received by %(user)s (%(company)s). "
                        "Reason: %(note)s. The rest is still in transit (%(backorder)s).",
                        receipt=picking.name, user=self.env.user.name,
                        company=picking.company_id.name, note=note,
                        backorder=backorder.name or _("backorder")))
            if picking.codeox_sale_id:
                picking._codeox_garment_received(received.product_id)
            picking.message_post(body=_("Transfer accepted by %s.", self.env.user.name))
            if picking.codeox_source_id:
                picking.codeox_source_id.sudo().message_post(body=_(
                    "Accepted by %(user)s (%(company)s).",
                    user=self.env.user.name, company=picking.company_id.name))
        return True

    def button_validate(self):
        # The factory transfer of an order with a paused manufacturing order is blocked.
        for picking in self.sudo().filtered(lambda p: p.is_factory and p.sale_id):
            if self.env['mrp.production'].sudo().search_count([
                    ('sale_id', '=', picking.sale_id.id), ('state', '=', 'paused')]):
                raise UserError(_(
                    "The manufacturing order of %s is paused. Resume it before you "
                    "move the garment to the store.", picking.sale_id.name))

        # Store delivery to the customer: the garment must be received first.
        for picking in self.filtered(lambda p: p.is_store and p.sale_id and p.state != 'done'):
            waiting = self.sudo().search([
                ('sale_id', '=', picking.sale_id.id), ('is_factory', '=', True),
                ('codeox_receipt_id', '!=', False)]).filtered(
                    lambda f: f.codeox_transfer_status != 'received')
            if waiting:
                raise UserError(_(
                    "The garment of %(order)s was sent from the factory but the branch has not "
                    "received it yet. Receive %(receipt)s first.",
                    order=picking.sale_id.name,
                    receipt=", ".join(waiting.mapped('codeox_receipt_id.name'))))

        # Receiver: validating the receipt accepts the transfer.
        receipts = self.filtered('codeox_is_receipt')
        if receipts:
            if not self.env.context.get('codeox_short_note'):
                for receipt in receipts.filtered(lambda r: r.state == 'assigned'):
                    short = receipt._codeox_short_lines()
                    received = receipt.move_ids.sudo().filtered(
                        lambda m: m.state not in ('done', 'cancel') and m.quantity > 0)
                    if short and received:
                        return receipt._open_short_wizard()
            receipts._accept_transfer()
        others = self - receipts
        if not others:
            return True

        # Manual internal transfer: validate the quantity the user typed, not the demand.
        for picking in others.filtered(
                lambda p: p.picking_type_code == 'internal' and not p.sale_id
                and not p.is_factory and not p.is_store
                and p.state not in ('draft', 'done', 'cancel')):
            picking._codeox_split_unsent()

        # Sender: a manual transfer between two companies goes to transit first.
        to_send = others.filtered(lambda p: p.state not in ('done', 'cancel')
                                  and p._is_manual_company_transfer())
        for picking in to_send:
            picking._send_to_transit()
        result = super(StockPicking, others).button_validate()
        if result is True:
            for picking in to_send.filtered(lambda p: p.state == 'done'):
                picking._create_transfer_receipt()
        else:
            # A wizard (backorder, immediate transfer) is open: the receipt is
            # created when the sender finishes it (see _action_done).
            pass
        return result

    def _action_done(self):
        # Odoo's sale_stock treats a move into a transit location, on a transfer
        # linked to a sale order, as a delivery and adds a line to the customer's
        # sale order. The factory transfer is not a delivery: switch that off.
        if self.filtered(lambda p: p.sale_id and p.codeox_final_location_id
                         and not p.codeox_is_receipt):
            self = self.with_context(codeox_skip_sale_line=True)
        res = super()._action_done()
        # Wizards (backorder / immediate) end here instead of in button_validate.
        for picking in self.filtered(
                lambda p: p.state == 'done' and p.codeox_final_location_id
                and not p.codeox_is_receipt and not p.codeox_receipt_id):
            picking._create_transfer_receipt()
        return res

    def _create_backorder_picking(self):
        backorder = super()._create_backorder_picking()
        if self.codeox_is_receipt:
            backorder.sudo().write({
                'codeox_is_receipt': True,
                'codeox_source_id': self.codeox_source_id.id,
                'codeox_final_location_id': self.codeox_final_location_id.id,
                'codeox_short_note': False,
                'codeox_sale_id': self.codeox_sale_id.id,
                'partner_id': self.partner_id.id,
                'origin': self.origin,
            })
        return backorder

    def action_cancel(self):
        # A transfer in transit cannot be cancelled by the receiver: the stock
        # would stay in transit. Administrator only.
        for picking in self.filtered(lambda p: p.codeox_is_receipt and p.state != 'done'):
            if not self.env.user.has_group('base.group_system') and not self.env.is_superuser():
                raise UserError(_(
                    "The receipt %s is a transfer in transit and cannot be cancelled. "
                    "Ask an administrator.", picking.name))
        return super().action_cancel()
