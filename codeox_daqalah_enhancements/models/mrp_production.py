# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    state = fields.Selection(
        selection_add=[('paused', 'Paused')],
        ondelete={'paused': 'set default'},
    )

    # ---- Master name / tailors ----
    # All tailors of the order (one per finished line); used to show, search
    # and group the manufacturing orders by tailor.
    tailor_ids = fields.Many2many(
        'hr.employee', 'mrp_production_tailor_rel', 'production_id', 'employee_id',
        string='Tailors', compute='_compute_tailor_ids', store=True,
    )

    @api.depends('finished_product_line_ids.tailor_id')
    def _compute_tailor_ids(self):
        for production in self:
            production.tailor_ids = production.finished_product_line_ids.tailor_id

    # ---- Pause ----
    # Stages an order can be paused from (before the garment is produced).
    PAUSABLE_STATES = ('confirmed', 'progress', 'to_close', 'cutting', 'tailoring')

    pause_reason = fields.Selection(
        [('design_change', 'Design change'), ('other', 'Other')],
        string='Pause Reason', copy=False, tracking=True)
    pause_note = fields.Char(string='Pause Note', copy=False)
    paused_from_state = fields.Char(copy=False)
    paused_sale_state = fields.Char(copy=False)
    paused_date = fields.Datetime(string='Paused On', copy=False)
    paused_by_id = fields.Many2one('res.users', string='Paused By', copy=False)

    can_manage_pause = fields.Boolean(compute='_compute_can_manage_pause')

    def _compute_can_manage_pause(self):
        allowed = self._has_pause_access()
        for production in self:
            production.can_manage_pause = allowed

    @api.model
    def _has_pause_access(self):
        return self.env.is_superuser() or self.env.user.has_group(
            'codeox_daqalah_enhancements.group_mo_pause')

    def _check_pause_access(self):
        """Pause, resume and cancel of a paused order need the toggle
        "MO Pause Access" on the user."""
        if not self._has_pause_access():
            raise UserError(_(
                "You do not have access to pause, resume or cancel a paused order. "
                "Ask an administrator to enable \"MO Pause Access\" on your user."))

    def _check_not_paused(self, action):
        for production in self:
            if production.state == 'paused':
                raise UserError(_(
                    "The manufacturing order %(mo)s is paused. Resume it before you %(action)s.",
                    mo=production.name, action=action))

    def action_open_pause_wizard(self):
        self.ensure_one()
        self._check_pause_access()
        if self.state not in self.PAUSABLE_STATES:
            raise UserError(_(
                "The manufacturing order %s cannot be paused in its current stage.", self.name))
        return {
            'name': _('Pause Order'),
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.pause.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_production_id': self.id},
        }

    def _pause(self, reason, note=False):
        """Pause the order: remember the stage, block the work, mark the sale order."""
        self._check_pause_access()
        for production in self:
            if production.state not in self.PAUSABLE_STATES:
                raise UserError(_(
                    "The manufacturing order %s cannot be paused in its current stage.",
                    production.name))
            sale = production.sale_id.sudo()
            production.write({
                'paused_from_state': production.state,
                'paused_sale_state': sale.product_state or False,
                'pause_reason': reason,
                'pause_note': note or False,
                'paused_date': fields.Datetime.now(),
                'paused_by_id': self.env.user.id,
                'state': 'paused',
            })
            if sale:
                sale.write({'product_state': 'paused'})
            production.message_post(body=_(
                "Order paused by %(user)s. Reason: %(reason)s%(note)s",
                user=self.env.user.name,
                reason=dict(self._fields['pause_reason'].selection).get(reason, reason),
                note=(' - %s' % note) if note else ''))

    def action_resume(self):
        """Resume a paused order in the stage it was paused from."""
        self._check_pause_access()
        for production in self:
            if production.state != 'paused':
                raise UserError(_("The manufacturing order %s is not paused.", production.name))
            sale = production.sale_id.sudo()
            production.write({
                'state': production.paused_from_state or 'progress',
                'paused_from_state': False,
                'pause_reason': False,
                'pause_note': False,
                'paused_date': False,
                'paused_by_id': False,
            })
            if sale and sale.product_state == 'paused':
                sale.write({'product_state': production.paused_sale_state or 'progress'})
            production.paused_sale_state = False
            production.message_post(body=_("Order resumed by %s.", self.env.user.name))
        return True

    def button_mark_done(self):
        self._check_not_paused(_("produce it"))
        return super().button_mark_done()

    def action_print_job_sheet(self):
        self._check_not_paused(_("print the job sheet"))
        return super().action_print_job_sheet()

    def action_open_tailoring_wizard(self):
        self._check_not_paused(_("assign a tailor"))
        return super().action_open_tailoring_wizard()

    def action_cancel(self):
        # Cancelling a paused order needs the same access as pausing it.
        if self.filtered(lambda p: p.state == 'paused'):
            self._check_pause_access()
        return super().action_cancel()
