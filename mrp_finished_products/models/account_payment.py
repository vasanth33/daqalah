# models/account_payment_inherit.py
from odoo import models,fields,api
from werkzeug.urls import url_encode
from odoo.exceptions import UserError,ValidationError


DEFAULT_NARRATION = (
    "1. يجب استلام الطلبية خلال 90 يوماً من تاريخها، وإلا سيتم إلغاؤها دون استرجاع العربون.<br>"
    "2. الشركة غير مسؤولة عن أي تلف أو تغيير في اللون ناتج عن سوء الاستخدام.<br>"
    "3. الفاتورة قابلة للتعديل في اليوم ذاته فقط.<br>"
    "4. الملابس الداخلية غير قابلة للاستبدال أو الاسترجاع نهائياً بعد الشراء، وذلك لأسباب صحية ونظافة عامة.<br>"
    "5. المنتجات الجاهزة قابلة للاستبدال خلال 7 أيام من تاريخ الشراء فقط، بشرط أن تكون غير مستخدمة، غير مرتدية، وبحالتهـا الأصلية مع وجود جميع البطاقات والتغليف الأصلي، وتقديم فاتورة الشراء الأصلية.<br>"
    "6. لا يُسمح بالاسترجاع النقدي، ويقتصر الاستبدال على المنتجات المتوفرة في المتجر.<br>"
    "7. يحق للإدارة رفض أي طلب استبدال في حال عدم الالتزام بالشروط المذكورة أعلاه."
    )


class AccountPayment(models.Model):
    _inherit = 'account.payment'
    _check_company_auto = False

    message_body = fields.Text(string="Message")
    share_link = fields.Char(string="Link")
    sale_order_id = fields.Many2one('sale.order',string="Sale Order")
    # bill_number = fields.Char('Bill Number',required=True)
    # sales_person_id = fields.Many2one(
    #     'hr.employee',
    #     required=True,
    #     domain="[('validate_payment', '=', True),('company_id', '=', company_id)]",
    #     default=lambda self: self._get_default_sales_person())
    # fcl_date = fields.Date('FCL Date',required=True,default=fields.Date.context_today)
    # del_date = fields.Date('DEL Date',required=True,default=fields.Date.context_today)
    is_advance_payment = fields.Boolean()
    is_sale_refund_page = fields.Boolean(default=False)
    # allocate_button = fields.Boolean(default=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self._context.get('default_is_sale_refund_page'):
            res['payment_type'] = 'outbound'
            # res['allocate_button'] = False
        return res

    def write(self, vals):
        # Prevent editing payment_type if coming from custom page
        if self._context.get('default_is_sale_refund_page') and 'payment_type' in vals:
            vals.pop('payment_type')
        return super().write(vals)
        
    def _get_default_sales_person(self):
        return self.env['hr.employee'].search(
            [('department_id.name', '=', 'Sales Team')],
            limit=1
        )
        
    def action_open_sale_order(self):
        return {
            'name': 'Sale Order',
            'view_mode': 'form',
            'res_model': 'sale.order',
            'res_id': self.sale_order_id.id if self.sale_order_id else False,
            'type': 'ir.actions.act_window',
        }    
            
    def action_post(self):
        if self.is_advance_payment:
            self.share_link = self.get_base_url() + self._get_share_url(redirect=True)
            self.message_body = (
                        f"Dear {self.partner_id.name},\n\n"
                        f"Please find the payment details below:\n\n"
                        f"Payment Reference: {self.name}\n"
                        f"Amount: {self.amount} {self.currency_id.name}\n"
                        f"Date: {self.date}\n\n"
                        f"You can view the payment details using the link below."
                    )
            # branch = self.env.user.branch_id if self.env.user.branch_id else False
            # Create Sale Order
            # existing_sale_order = self.env['sale.order'].search([('partner_id','=',self.partner_id.id),('date_order','=',self.date),('bill_number','=',self.memo)])
            # if not existing_sale_order:
            #     sale_order = self.env['sale.order'].create({
            #         'partner_id': self.partner_id.id if self.partner_id else False,
            #         'date_order': self.date,
            #         # 'branch_id': branch.id if branch else False,
            #         'company_id':self.company_id.id if self.company_id else False,
            #         'state': 'draft',
            #         'bill_number':self.bill_number,
            #         'sales_person_id':self.sales_person_id.id,
            #         'fcl_date':self.fcl_date,
            #         'del_date':self.del_date,
            #         'amount_advance':self.amount,
            #     })
            #     self.sale_order_id = sale_order.id
            self.action_send_email() 
        return super(AccountPayment, self).action_post()
    
    def action_send_email(self):
        recipient_ids = self.env['res.partner'].search([('name','=','Department Person')],limit=1)
        if recipient_ids and not recipient_ids:
            raise ValidationError(
                _("Please create email address for the receipient !!.")
            )
            
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        payment_url = f"{base_url}/web#id={self.id}&model=account.payment&view_type=form"
        attachments = self.env['ir.attachment'].search([
            ('res_model', '=', 'account.payment'),
            ('res_id', '=', self.id),
            ('type', '=', 'binary'),
        ])
        message_html = (self.message_body or '').replace('\n', '<br/>')
        mail_values = {
            'subject': f"Payment Details - {self.name}",
            'body_html' : f"""
                <div>
                    <p>{message_html}</p>
                    <p><a href="{payment_url}">Click here to view payment</a></p>
                </div>
             """,
            'email_to': ','.join(recipient_ids.mapped('email')),
            'attachment_ids': [(6, 0, attachments.ids)] if attachments else False,
        }
        self.env['mail.mail'].create(mail_values).send()

    def _get_share_url(self, redirect=False, signup_partner=False, pid=None, share_token=True):
        self.ensure_one()
        if redirect:
            # model / res_id used by mail/view to check access on record
            params = {
                'model': self._name,
                'res_id': self.id,
            }
        else:
            params = {}
        if share_token and hasattr(self, 'access_token'):
            params['access_token'] = self._portal_ensure_token()
        if pid:
            params['pid'] = pid
            params['hash'] = self._sign_token(pid)
        if signup_partner and hasattr(self, 'partner_id') and self.partner_id:
            params.update(self.partner_id.signup_get_auth_param()[self.partner_id.id])

        return '%s?%s' % ('/mail/view' if redirect else self.access_url, url_encode(params))

    @api.depends('company_id', 'partner_id')
    def _compute_journal_id(self):
        for payment in self:
            payment.journal_id = self.env['account.journal'].search([('name', '=', 'Customer Advance')],limit=1)
            payment.is_advance_payment = True

class AccountPaymentRegister(models.TransientModel):
    """inherited account payment register wizard models"""
    _inherit = 'account.payment.register'


    def _create_payment_vals_from_wizard(self, batch_result):
        vals = super()._create_payment_vals_from_wizard(batch_result)
        if self.line_ids:
            so_name = self.line_ids.move_id[0].invoice_origin
            if so_name and so_name.startswith("S"):
                sale_order = self.env['sale.order'].search([('name','=',so_name)])
                if sale_order:
                    bill_number = sale_order.bill_number_full or ''
                    sales_person_id = sale_order.sales_person_id.id if sale_order.sales_person_id else False
                    # vals.update({'bill_number': bill_number,'sales_person_id':sales_person_id})
        return vals

class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            debit_move = rec.debit_move_id.move_id
            credit_move = rec.credit_move_id.move_id

            # Check if one of them is an invoice and the other is a payment
            invoice = False
            payment = False

            if debit_move.move_type in ['out_invoice', 'out_refund', 'in_invoice', 'in_refund']:
                invoice = debit_move
            elif credit_move.move_type in ['out_invoice', 'out_refund', 'in_invoice', 'in_refund']:
                invoice = credit_move

            if debit_move.origin_payment_id:
                payment = debit_move.origin_payment_id
            elif credit_move.origin_payment_id:
                payment = credit_move.origin_payment_id

            # Link payment to invoice if found
            if invoice and payment:
                if payment not in invoice.origin_payment_id:
                    invoice.write({'origin_payment_id': [(4, payment.id)]})
        return records

class AccountMove(models.Model):
    _inherit = 'account.move'
  
    credit_limit = fields.Float(
        string='Credit Limit',
        compute='_compute_partner_credit_limit',
        store=False,
        group_operator='avg'
    )
    _default_narration = (
        "١. يجب استلام الطلبية خلال ٩٠ يوماً من تاريخها، وإلا سيتم إلغاؤها دون استرجاع العربون.<br/>"
        "٢. الشركة غير مسؤولة عن أي تلف أو تغيير في اللون ناتج عن سوء الاستخدام.<br/>"
        "٣. الفاتورة قابلة للتعديل في اليوم ذاته فقط.<br/>"
        "٤. الملابس الداخلية غير قابلة للاستبدال أو الاسترجاع نهائياً بعد الشراء، وذلك لأسباب صحية ونظافة عامة.<br/>"
        "٥. المنتجات الجاهزة قابلة للاستبدال خلال ٧ أيام من تاريخ الشراء فقط، بشرط أن تكون غير مستخدمة، غير مرتدية، وبحالتهـا الأصلية مع وجود جميع البطاقات والتغليف الأصلي، وتقديم فاتورة الشراء الأصلية.<br/>"
        "٦. لا يُسمح بالاسترجاع النقدي، ويقتصر الاستبدال على المنتجات المتوفرة في المتجر.<br/>"
        "٧. يحق للإدارة رفض أي طلب استبدال في حال عدم الالتزام بالشروط المذكورة أعلاه."
    )    

    # Override the narration field with a default value
    narration = fields.Html(
        string='Terms and Conditions',
        default=lambda self: self._default_narration
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to set default narration if not provided"""
        for vals in vals_list:
            # Set default narration if it's not already in vals or is empty
            if 'narration' not in vals or not vals.get('narration'):
                vals['narration'] = self._default_narration
        return super(AccountMove, self).create(vals_list)

    def write(self, vals):
        """Override write to ensure narration is set when invoice is created from SO"""
        res = super(AccountMove, self).write(vals)
        # If narration is empty after write, set the default
        for record in self:
            if not record.narration and record.move_type in ('out_invoice', 'in_invoice', 'out_refund', 'in_refund'):
                record.narration = self._default_narration
        return res
    
    # @api.model
    # def default_get(self, fields_list):
    #     res = super().default_get(fields_list)
    #     # if 'narration' in fields_list:
    #     res['narration'] = DEFAULT_NARRATION
    #     return res

    @api.depends('partner_id')
    def _compute_partner_credit_limit(self):
        for rec in self:
            rec.credit_limit = rec.partner_id.credit_limit or 0.0
            self.narration = self.DEFAULT_NARRATION
             
    def _get_invoice_in_payment_state(self):
        # OVERRIDE to enable the 'in_payment' state on invoices.
        return 'paid'



class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    @api.model
    def _prepare_reconciliation_amls(self, values_list, shadowed_aml_values=None):
        """ Prepare the partials on the current journal items to perform the reconciliation.
        Note: The order of records in self is important because the journal items will be reconciled using this order.

        :param values_list: A list of dictionaries, one for each aml.
        :param shadowed_aml_values: A mapping aml -> dictionary to replace some original aml values to something else.
                                    This is usefull if you want to preview the reconciliation before doing some changes
                                    on amls like changing a date or an account.
        :return: a tuple of
            1) list of vals for partial reconciliation creation,
            2) the list of vals for the exchange difference entries to be created
        """
        debit_values_list = iter([
            x
            for x in values_list
            if x['aml']._get_reconciliation_aml_field_value('balance', shadowed_aml_values) > 0.0
               or x['aml']._get_reconciliation_aml_field_value('amount_currency', shadowed_aml_values) > 0.0
        ])
        credit_values_list = iter([
            x
            for x in values_list
            if x['aml']._get_reconciliation_aml_field_value('balance', shadowed_aml_values) < 0.0
               or x['aml']._get_reconciliation_aml_field_value('amount_currency', shadowed_aml_values) < 0.0
        ])
        debit_values = None
        credit_values = None
        fully_reconciled_aml_ids = set()

        all_results = []
        while True:

            # ==== Find the next available lines ====
            # For performance reasons, the partials are created all at once meaning the residual amounts can't be
            # trusted from one iteration to another. That's the reason why all residual amounts are kept as variables
            # and reduced "manually" every time we append a dictionary to 'partials_values_list'.

            # Move to the next available debit line.
            if not debit_values:
                debit_values = next(debit_values_list, None)
                if not debit_values:
                    break

            # Move to the next available credit line.
            if not credit_values:
                credit_values = next(credit_values_list, None)
                if not credit_values:
                    break

            # ==== Compute the amounts to reconcile ====

            results = self._prepare_reconciliation_single_partial(
                debit_values,
                credit_values,
                shadowed_aml_values=shadowed_aml_values,
            )
            if results.get('partial_values'):
                all_results.append(results)
            if results['debit_values'] is None:
                fully_reconciled_aml_ids.add(debit_values['aml'].id)
                debit_values = None
            if results['credit_values'] is None:
                fully_reconciled_aml_ids.add(credit_values['aml'].id)
                credit_values = None

        return all_results, fully_reconciled_aml_ids
