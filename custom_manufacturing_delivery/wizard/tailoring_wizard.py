from odoo import models, fields, api
from odoo.exceptions import ValidationError


class TailoringWizardLine(models.TransientModel):
    _name = 'tailoring.wizard.line'
    _description = 'Tailoring Wizard Line'

    wizard_id = fields.Many2one('tailoring.wizard', string='Wizard', required=True, ondelete='cascade')
    tailor_id = fields.Many2one(
        'hr.employee', string='Tailor', required=True,
        domain="[('is_tailor', '=', True)]"
    )
    qty = fields.Float(string='Quantity', required=True, default=1.0)


class TailoringWizard(models.TransientModel):
    _name = 'tailoring.wizard'
    _description = 'Tailoring Assignment Wizard'

    production_id = fields.Many2one('mrp.production', string='Production Order', required=True)
    line_ids = fields.One2many(
        'tailoring.wizard.line', 'wizard_id', string='Tailors'
    )

    @api.constrains('line_ids')
    def _check_lines(self):
        for wizard in self:
            if not wizard.line_ids:
                raise ValidationError("Please add at least one tailor before assigning.")
            for line in wizard.line_ids:
                if line.qty <= 0:
                    raise ValidationError("Quantity must be greater than zero for all tailors.")
            tailors = wizard.line_ids.mapped('tailor_id')
            if len(tailors) != len(set(tailors.ids)):
                raise ValidationError("The same tailor cannot be added more than once.")
            
            total_qty = sum(wizard.line_ids.mapped('qty'))
            mo = wizard.production_id
            mo_qty = mo.product_qty

            so_qty = None
            if mo.sale_id:
                sale = mo.sale_id.sudo()
                so_qty = sum(
                    line.product_uom_qty
                    for line in sale.order_line
                    if line.product_id == mo.product_id
                )

            limit_qty = so_qty if so_qty is not None else mo_qty
            limit_label = "Sale Order" if so_qty is not None else "Manufacturing Order"

            if total_qty > limit_qty:
                raise ValidationError(
                    f"Total assigned quantity ({total_qty}) exceeds the {limit_label} quantity ({limit_qty})."
                )
                
    def action_assign_tailor(self):
        """Assign multiple tailors to production order and create finished lines per tailor"""
        self.ensure_one()

        if not self.line_ids:
            raise ValidationError("Please add at least one tailor before assigning.")

        FinishedLine = self.env['manufacturing.finished.line'].sudo()

        # Remove existing finished lines for this MO so we start fresh
        existing = FinishedLine.search([('mo_id', '=', self.production_id.id)])
        existing.unlink()

        # Create one finished line per tailor with given qty
        for line in self.line_ids:
            FinishedLine.create({
                'name': f"{self.production_id.name} - {line.tailor_id.name}",
                'mo_id': self.production_id.id,
                'sale_order_id': self.production_id.sale_id.id if self.production_id.sale_id else False,
                'product_id': self.production_id.product_id.id,
                'tailor_id': line.tailor_id.id,
                'quantity': line.qty,
                'state': 'stitching',
            })
            
        # Update MO: store first tailor on production (for backward compat) and set state
        first_tailor = self.line_ids[0].tailor_id
        self.production_id.sudo().write({
            'tailor_id': first_tailor.id,
            'state': 'tailoring',
            'show_produce_all': True,
        })
        self.production_id.sale_id.sudo().write({'product_state': 'tailoring'})
        return {'type': 'ir.actions.act_window_close'}
