from odoo import models, fields, api
from odoo.exceptions import ValidationError,UserError

class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    approval_state = fields.Selection([
        ('draft', 'Draft'),
        ('to_approve', 'To Approve'),
        ('approved', 'Approved')
    ], string="Approval Status", default='draft', readonly=True, copy=False)

    def action_request_approval(self):
        self.write({'approval_state': 'to_approve'})

    def action_approve(self):
        self.write({'approval_state': 'approved'})

    # Override confirm method to block unapproved POs
    def button_confirm(self):
        for order in self:
            if order.approval_state != 'approved':
                raise UserError("Purchase Order must be approved before confirmation!")
        return super(PurchaseOrder, self).button_confirm()
