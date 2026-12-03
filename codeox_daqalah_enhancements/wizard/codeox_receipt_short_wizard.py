# -*- coding: utf-8 -*-
from odoo import models, fields, _
from odoo.exceptions import UserError


class CodeoxReceiptShortWizard(models.TransientModel):
    _name = 'codeox.receipt.short.wizard'
    _description = 'Why is the received quantity short?'

    picking_id = fields.Many2one('stock.picking', string='Receipt', required=True)
    note = fields.Text(string='Reason', required=True)

    def action_confirm(self):
        self.ensure_one()
        if not (self.note or '').strip():
            raise UserError(_("Please write why the quantity is short."))
        self.picking_id.with_context(
            codeox_short_note=self.note.strip(),
        ).button_validate()
        return {'type': 'ir.actions.act_window_close'}
