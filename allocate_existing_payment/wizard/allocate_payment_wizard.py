# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class AllocatePaymentWizard(models.TransientModel):
    _name = 'allocate.existing.payment.wizard'
    _description = 'Allocate an existing posted payment across multiple invoices'

    payment_id = fields.Many2one('account.payment', string='Payment', required=True)
    partner_id = fields.Many2one('res.partner', string='Customer', related='payment_id.partner_id', store=True)
    company_id = fields.Many2one('res.company', string='Company', related='payment_id.company_id', store=True)
    currency_id = fields.Many2one('res.currency', string='Currency', related='payment_id.currency_id', store=True)
    payment_unreconciled_amount = fields.Monetary(string='Available Amount', currency_field='currency_id', readonly=True)
    allocation_line_ids = fields.One2many('allocate.existing.payment.line', 'wizard_id', string='Allocations')


    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ctx = self.env.context
        active_id = ctx.get('active_id')
        active_model = ctx.get('active_model')
        # If opened from payment form, prefill payment and load open invoices
        if active_model == 'account.payment' and active_id:
            payment = self.env['account.payment'].browse(active_id)
            res['payment_id'] = payment.id
            res['company_id'] = payment.company_id.id
            # compute unreconciled amount on payment (positive for inbound)
            # We'll compute amount based on unreconciled receivable lines on payment move.
            # unreconciled = 0.0
            # if payment.move_id:
            #     # sum of unreconciled sign-corrected balances in payment currency
            #     for l in payment.move_id.line_ids.filtered(lambda l: l.account_id.internal_type == 'receivable' and not l.reconciled):
            #         # Use balance in payment currency: amount_currency if set or balance
            #         amt = l.amount_currency if l.currency_id and l.currency_id == payment.currency_id and l.amount_currency else l.balance
            #         unreconciled += -amt if l.credit else amt
            # res['payment_unreconciled_amount'] = unreconciled
            # # Load open invoices for same partner
            # invs = self.env['account.move'].search([
            #     ('partner_id', '=', payment.partner_id.id),
            #     ('move_type', 'in', ('out_invoice','out_refund')),
            #     ('state','=', 'posted'),
            #     ('payment_state','not in', ('paid','in_payment')),
            #     ('company_id','=', payment.company_id.id),
            #     ('currency_id','=', payment.currency_id.id),
            # ], order='invoice_date asc, id asc')
            # lines = []
            # for inv in invs:
            #     residual = inv.amount_residual if inv.currency_id == inv.company_id.currency_id else inv.amount_residual_currency
            #     lines.append((0,0,{
            #         'move_id': inv.id,
            #         'name': inv.name or inv.ref or inv.display_name,
            #         'invoice_date': inv.invoice_date or inv.invoice_date,
            #         'currency_id': inv.currency_id.id,
            #         'residual': residual,
            #         'amount_to_allocate': 0.0,
            #     }))
            # res['allocation_line_ids'] = lines
        return res

    def fetch_payment_data(self):
        """Populate allocation lines for the selected payment"""
        self.ensure_one()
        payment = self.payment_id
        if not payment:
            raise ValidationError("Please select a payment first.")

        # Compute unreconciled amount
        unreconciled = 0.0
        if payment.move_id:
            for l in payment.move_id.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled):
                amt = l.amount_currency if l.currency_id and l.currency_id == payment.currency_id and l.amount_currency else l.balance
                unreconciled += -amt if l.credit else amt
        self.payment_unreconciled_amount = unreconciled

        # Load open invoices
        invs = self.env['account.move'].sudo().search([
            ('partner_id','=', payment.partner_id.id),
            ('move_type','in', ('out_invoice','out_refund')),
            ('state','=','posted'),
            ('payment_state','not in', ('paid','in_payment')),
            # ('company_id','=', payment.company_id.id),
            ('currency_id','=', payment.currency_id.id),
        ], order='invoice_date asc, id asc')

        lines = []
        for inv in invs:
            sale_order = False
            name = ''
            residual = inv.amount_residual if inv.currency_id == inv.company_id.currency_id else inv.amount_residual_currency
            if inv.invoice_origin:
                sale_order = self.env['sale.order'].search([('name','=',inv.invoice_origin)],limit=1)
                if sale_order:
                    if sale_order.bill_number_value:
                        name = sale_order.bill_number+'-'+sale_order.bill_number_value
                    else:
                        name = sale_order.bill_number   
                lines.append((0, 0, {
                    'move_id': inv.id,
                    'name': name,
                    'invoice_date': inv.invoice_date,
                    'currency_id': inv.currency_id.id,
                    'residual': residual,
                    'amount_to_allocate': 0.0,
                    'sale_id': sale_order.id if sale_order else False,
                }))
        self.allocation_line_ids = lines
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'allocate.existing.payment.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'view_id': self.env.ref('allocate_existing_payment.view_allocate_payment_wizard_form').id,
            'target': 'new',
        }
    
    def _validate_allocations(self):
        if not self.payment_id:
            raise ValidationError('Select a payment.')
        total = sum(self.allocation_line_ids.mapped('amount_to_allocate'))
        if total <= 0:
            raise ValidationError('Enter allocation amounts greater than 0.')
        if total - float(self.payment_unreconciled_amount) > 1e-8:
            raise ValidationError('Total allocation (%.2f) exceeds available payment amount (%.2f).' % (
                total, float(self.payment_unreconciled_amount)))
        for line in self.allocation_line_ids:
            if line.amount_to_allocate < 0:
                raise ValidationError('Allocation cannot be negative for invoice %s' % (line.name))
            if line.amount_to_allocate - float(line.residual) > 1e-8:
                raise ValidationError('Allocation for %s (%.2f) exceeds invoice residual (%.2f)' % (
                    line.name, float(line.amount_to_allocate), float(line.residual)))

    def action_allocate(self):
        self.ensure_one()
        self._validate_allocations()
        payment = self.payment_id
    
        for alloc in self.allocation_line_ids.filtered(lambda l: l.amount_to_allocate > 0):
            inv = alloc.move_id
            inv_line = inv.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled)
            pay_line = payment.move_id.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled)
    
            # Compute in company currency for both lines
            company_currency = payment.company_id.currency_id
            inv_company_balance = abs(inv_line.balance)
            pay_company_balance = abs(pay_line.balance)
    
            # Use the minimum company currency residual to avoid mismatch
            amount_company = min(inv_company_balance, pay_company_balance, alloc.amount_to_allocate)
            amount_currency = alloc.amount_to_allocate  # keep original for display
    
            debit_move = inv_line if inv_line.debit > 0 else pay_line
            credit_move = pay_line if pay_line.credit > 0 else inv_line
    
            # Create reconcile entry with bypass flag
            self.env['account.partial.reconcile'].with_context(skip_exchange_difference_allocation=True).create({
                'debit_move_id': int(debit_move.id),
                'credit_move_id': int(credit_move.id),
                'amount': amount_company,  # company currency amount
                'debit_amount_currency': amount_currency,
                'credit_amount_currency': amount_currency,
                'debit_currency_id': payment.currency_id.id,
                'credit_currency_id': payment.currency_id.id,
                'company_currency_id': company_currency.id,
                'max_date': payment.date,
            })
        # payment.allocate_button = False
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'view_mode': 'form',
            'res_id': payment.id,
            'target': 'current',
        }


class AllocatePaymentLine(models.TransientModel):
    _name = 'allocate.existing.payment.line'
    _description = 'Allocation line for existing payment'

    wizard_id = fields.Many2one('allocate.existing.payment.wizard', ondelete='cascade', required=True)
    move_id = fields.Many2one('account.move', string='Invoice', required=True,
                              domain=[('move_type','in',('out_invoice','out_refund')),('state','=','posted')])
    name = fields.Char(string='Bill Number', readonly=True)
    invoice_date = fields.Date(string='Invoice Date', readonly=True)
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True)
    residual = fields.Monetary(string='Residual', currency_field='currency_id', readonly=True)
    amount_to_allocate = fields.Monetary(string='Allocate Amount', currency_field='currency_id')
    sale_id = fields.Many2one('sale.order', string='Sale Order')


class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    @api.model_create_multi
    def create(self, vals_list):
        ctx = self.env.context
        if ctx.get('skip_exchange_difference_allocation'):
            # Mark as reconciled without exchange difference
            for vals in vals_list:
                vals['exchange_move_id'] = False
        return super(AccountPartialReconcile, self).create(vals_list)

    def _create_exchange_difference_move(self, *args, **kwargs):
        if self.env.context.get('skip_exchange_difference_allocation'):
            return self.env['account.move']  # return empty to skip creation
        return super()._create_exchange_difference_move(*args, **kwargs)
