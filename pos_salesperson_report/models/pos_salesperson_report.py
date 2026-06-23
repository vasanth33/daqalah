# -*- coding: utf-8 -*-
from odoo import models, fields, api, tools
from odoo.exceptions import UserError
from datetime import datetime, timedelta


class POSSalespersonReport(models.Model):
    _name = 'report.pos.salesperson'
    _description = 'POS Salesperson Sales Report'
    _auto = False
    _order = 'date desc, salesperson_id'

    date = fields.Date(string='Date', readonly=True)
    salesperson_id = fields.Many2one('res.users', string='Salesperson', readonly=True)
    session_id = fields.Many2one('pos.session', string='Session', readonly=True)
    order_count = fields.Integer(string='Orders', readonly=True)
    total_sales = fields.Float(string='Total Sales', readonly=True)
    payment_bank = fields.Float(string='Bank Payment', readonly=True)
    payment_cash = fields.Float(string='Cash Payment', readonly=True)


class PosSalespersonReportWizard(models.TransientModel):
    _name = 'pos.salesperson.report.wizard'
    _description = 'POS Salesperson Report Wizard'

    date_from = fields.Date(
        string="Date From",
        required=True,
        default=fields.Date.context_today,
    )
    date_to = fields.Date(
        string="Date To",
        required=True,
        default=fields.Date.context_today,
    )
    salesperson_ids = fields.Many2many(
        'res.users',
        string="Salespersons",
        help="Leave empty to include all salespersons.",
    )
    branch_ids = fields.Many2many(
        'pos.config',
        string="Branches / Shops",
        help="Leave empty to include all branches.",
    )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _base_pos_domain(self):
        """Return the base domain for pos.order filtered by period + branches."""
        domain = [
            ('date_order', '>=', f'{self.date_from} 00:00:00'),
            ('date_order', '<=', f'{self.date_to} 23:59:59'),
            ('state', '!=', 'draft'),
        ]
        if self.branch_ids:
            domain.append(('config_id', 'in', self.branch_ids.ids))
        return domain

    def _base_payment_domain(self):
        """Return the base domain for account.payment filtered by period."""
        return [
            ('date', '>=', f'{self.date_from} 00:00:00'),
            ('date', '<=', f'{self.date_to} 23:59:59'),
        ]

    def _compute_payment_totals(self, orders):
        """Return (cash_total, card_total) for a recordset of pos.orders."""
        cash_total = 0.0
        card_total = 0.0
        for order in orders:
            payment_id = self.env['pos.payment'].search(
                [('pos_order_id', '=', order.id)], limit=1
            )
            if payment_id and payment_id.payment_method_id.name == 'Cash':
                cash_total += order.amount_paid
            else:
                card_total += order.amount_paid
        return cash_total, card_total

    def _get_report_data(self):
        """
        Build and return the full report data dict used by the QWeb template.

        Structure
        ---------
        {
            'date_from': str,
            'date_to':   str,
            'pos_total': float,          # grand total POS across all branches
            'sale_total': float,         # account.payment total (sales orders)
            'payment_bank': float,
            'payment_cash': float,
            'branch_records': [          # one entry per branch
                {
                    'branch': str,
                    'pos_total': float,
                    'payment_cash': float,
                    'payment_bank': float,
                    'salesperson_records': [
                        {'salesperson': str, 'total_sales': float},
                        ...
                    ],
                },
                ...
            ],
            'salesperson_summary': [     # cross-branch salesperson totals
                {'salesperson': str, 'total_sales': float},
                ...
            ],
        }
        """
        # ---- global POS orders (may be filtered by branch) ----
        pos_orders = self.env['pos.order'].search(self._base_pos_domain())

        # Salesperson filter — applied after the branch filter
        if self.salesperson_ids:
            pos_orders = pos_orders.filtered(
                lambda o: o.user_id and o.user_id.id in self.salesperson_ids.ids
            )

        global_cash, global_card = self._compute_payment_totals(pos_orders)
        pos_order_total = sum(o.amount_paid for o in pos_orders)

        # ---- account.payment totals (sales-order invoicing) ----
        sales_order_total = 0.0
        payment_ids = self.env['account.payment'].search(self._base_payment_domain())
        for payment in payment_ids:
            if payment.journal_id.name == 'Customer Advance':
                continue
            sign = -1 if payment.payment_type == 'outbound' else 1
            sales_order_total += sign * payment.amount
            if payment.payment_method_line_id.name == 'Cash':
                global_cash += sign * payment.amount
            else:
                global_card += sign * payment.amount

        # ---- branch breakdown ----
        branch_records = []
        # Determine which branches to iterate
        if self.branch_ids:
            branches = self.branch_ids
        else:
            # All branches that appear in the result set
            branches = pos_orders.mapped('config_id')

        for branch in branches:
            branch_orders = pos_orders.filtered(lambda o: o.config_id.id == branch.id)
            b_cash, b_card = self._compute_payment_totals(branch_orders)
            b_total = sum(o.amount_paid for o in branch_orders)

            # Salesperson breakdown within this branch
            salespersons = branch_orders.mapped('user_id')
            sp_records = []
            for sp in salespersons:
                sp_orders = branch_orders.filtered(
                    lambda o, sid=sp.id: o.user_id.id == sid
                )
                sp_records.append({
                    'salesperson': sp.name,
                    'total_sales': sum(o.amount_paid for o in sp_orders),
                })
            sp_records.sort(key=lambda r: -r['total_sales'])

            branch_records.append({
                'branch': branch.name,
                'pos_total': b_total,
                'payment_cash': b_cash,
                'payment_bank': b_card,
                'salesperson_records': sp_records,
            })

        branch_records.sort(key=lambda r: -r['pos_total'])

        # ---- cross-branch salesperson summary ----
        salesperson_summary_map = {}
        for sp in pos_orders.mapped('user_id'):
            sp_orders = pos_orders.filtered(lambda o, sid=sp.id: o.user_id.id == sid)
            salesperson_summary_map[sp.name] = salesperson_summary_map.get(sp.name, 0.0) + sum(
                o.amount_paid for o in sp_orders
            )
        salesperson_summary = sorted(
            [{'salesperson': k, 'total_sales': v} for k, v in salesperson_summary_map.items()],
            key=lambda r: -r['total_sales'],
        )

        return {
            'date_from': self.date_from.strftime('%Y-%m-%d'),
            'date_to': self.date_to.strftime('%Y-%m-%d'),
            'pos_total': pos_order_total,
            'sale_total': sales_order_total,
            'payment_bank': global_card,
            'payment_cash': global_cash,
            'branch_records': branch_records,
            'salesperson_summary': salesperson_summary,
        }

    def action_print_report(self):
        return self.env.ref(
            'pos_salesperson_report.action_report_pos_salesperson_pdf'
        ).report_action(self)
