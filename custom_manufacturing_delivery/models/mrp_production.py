# -*- coding: utf-8 -*-

from odoo import models, fields,api
from odoo.tools import float_compare, float_round, float_is_zero, format_datetime


class MrpProduction(models.Model):
    _inherit = 'mrp.production'
    

    state = fields.Selection(
        selection_add=[
            ('cutting', 'Cutting'),
            ('tailoring', 'Tailoring'),
            ('in_transit', 'In-Transit'),
            ('ready', 'Ready'),
        ],
        ondelete={
            'cutting': 'set default',
            'tailoring': 'set default',
            'in_transit': 'set default',
            'ready': 'set default',
        }, default='draft', required=True, copy=False, tracking=True
    )

    def action_open_tailoring_wizard(self):
        """Open the tailoring wizard"""
        return {
            'name': 'Assign Tailor',
            'type': 'ir.actions.act_window',
            'res_model': 'tailoring.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_production_id': self.id,
            }
        }
        
    @api.depends(
        'move_raw_ids.state', 'move_raw_ids.quantity', 'move_finished_ids.state',
        'workorder_ids.state', 'product_qty', 'qty_producing', 'move_raw_ids.picked')
    def _compute_state(self):
        """ Compute the production state. This uses a similar process to stock
        picking, but has been adapted to support having no moves. This adaption
        includes some state changes outside of this compute.

        There exist 3 extra steps for production:
        - progress: At least one item is produced or consumed.
        - to_close: The quantity produced is greater than the quantity to
        produce and all work orders has been finished.
        """
        for production in self:
            if not production.state or not production.product_uom_id or not (production.id or production._origin.id):
                production.state = 'draft'
            elif production.state == 'cancel' or (production.move_finished_ids and all(move.state == 'cancel' for move in production.move_finished_ids)):
                production.state = 'cancel'
            # elif (
            #     production.state == 'done'
            #     or (production.move_raw_ids and all(move.state in ('cancel', 'done') for move in production.move_raw_ids))
            #     and all(move.state in ('cancel', 'done') for move in production.move_finished_ids)
            # ):
            #     production.state = 'done'
            # elif production.workorder_ids and all(wo_state in ('done', 'cancel') for wo_state in production.workorder_ids.mapped('state')):
            #     production.state = 'to_close'
            # elif not production.workorder_ids and float_compare(production.qty_producing, production.product_qty, precision_rounding=production.product_uom_id.rounding) >= 0:
            #     production.state = 'to_close'
            # elif any(wo_state in ('progress', 'done') for wo_state in production.workorder_ids.mapped('state')):
            #     production.state = 'progress'
            # elif production.product_uom_id and not float_is_zero(production.qty_producing, precision_rounding=production.product_uom_id.rounding):
            #     production.state = 'progress'
            # elif any(production.move_raw_ids.mapped('picked')):
            #     production.state = 'progress'
        