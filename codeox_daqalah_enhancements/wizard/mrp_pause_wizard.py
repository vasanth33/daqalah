# -*- coding: utf-8 -*-
from odoo import models, fields, _
from odoo.exceptions import UserError


class MrpPauseWizard(models.TransientModel):
    _name = 'mrp.pause.wizard'
    _description = 'Pause Manufacturing Order'

    production_id = fields.Many2one('mrp.production', string='Manufacturing Order', required=True)
    reason = fields.Selection(
        [('design_change', 'Design change'), ('other', 'Other')],
        string='Reason', required=True, default='design_change')
    note = fields.Char(string='Note')

    def action_pause(self):
        self.ensure_one()
        if self.reason == 'other' and not (self.note or '').strip():
            raise UserError(_("Please write a note when the reason is Other."))
        self.production_id._pause(self.reason, (self.note or '').strip())
        return {'type': 'ir.actions.act_window_close'}
