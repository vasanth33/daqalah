# -*- coding: utf-8 -*-
from collections import defaultdict

from odoo import models, fields


class StockMove(models.Model):
    _inherit = 'stock.move'

    # Per line: what the sender sent, what the receiver has received so far
    # (all receipts and backorders of the transfer) and what is still in transit.
    codeox_sent_qty = fields.Float(
        string='Sent', compute='_compute_codeox_qty', digits='Product Unit of Measure')
    codeox_received_qty = fields.Float(
        string='Received', compute='_compute_codeox_qty', digits='Product Unit of Measure')
    codeox_transit_qty = fields.Float(
        string='In Transit', compute='_compute_codeox_qty', digits='Product Unit of Measure')

    def _compute_codeox_qty(self):
        cache = {}
        for move in self:
            sent = received = 0.0
            picking = move.picking_id
            if picking and (picking.codeox_receipt_id or picking.codeox_is_receipt):
                if picking.id not in cache:
                    sender, receipts = picking._codeox_chain()
                    sent_by, got_by = defaultdict(float), defaultdict(float)
                    for m in sender.move_ids.sudo().filtered(lambda m: m.state == 'done'):
                        sent_by[m.product_id.id] += m.quantity
                    for m in receipts.filtered(lambda r: r.state == 'done').move_ids.filtered(
                            lambda m: m.state == 'done'):
                        got_by[m.product_id.id] += m.quantity
                    cache[picking.id] = (sent_by, got_by)
                sent_by, got_by = cache[picking.id]
                sent = sent_by.get(move.product_id.id, 0.0)
                received = got_by.get(move.product_id.id, 0.0)
            move.codeox_sent_qty = sent
            move.codeox_received_qty = received
            move.codeox_transit_qty = sent - received

    def _trigger_assign(self):
        # Stock that arrives in the Inter-company transit location may be
        # reserved by a waiting receipt of ANOTHER company. The sender's user
        # has no access to that company, so this step runs with system rights
        # (it only reserves stock, it does not move anything).
        transit = self.filtered(lambda m: m.location_dest_id.usage == 'transit')
        other = self - transit
        if transit:
            super(StockMove, transit.sudo())._trigger_assign()
        if other:
            super(StockMove, other)._trigger_assign()
        return True
