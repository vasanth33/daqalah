# -*- coding: utf-8 -*-
from odoo import models, fields, api


class PosProductReportWizard(models.TransientModel):
    _name = 'pos.product.report.wizard'
    _description = 'POS Product Sold Report Wizard'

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
    branch_ids = fields.Many2many(
        'pos.config',
        string="Branches / Shops",
        help="Leave empty to include all branches.",
    )
    category_ids = fields.Many2many(
        'product.category',
        string="Product Categories",
        help="Leave empty to include all categories.",
    )
    salesperson_ids = fields.Many2many(
        'hr.employee',
        string="Salespersons",
        domain=[('is_sales_person', '=', True)],
        help="Leave empty to include all salespersons.",
    )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _get_product_category(self, line):
        """
        Safely resolve a product's category name.
        Works regardless of whether pos_category_id or categ_id is used
        in this Odoo version, falling back gracefully.
        """
        prod = line.product_id
        # Odoo 16/17/18: product.template.categ_id (product.category)
        try:
            cat = prod.categ_id
            if cat:
                return cat.id, cat.name
        except Exception:
            pass
        return False, 'Uncategorised'

    def _build_cat_products(self, cat_lines):
        """Aggregate lines by product → list of product dicts sorted by net amount."""
        prod_map = {}
        for line in cat_lines:
            pid = line.product_id.id
            price_unit = line.price_unit or 0.0
            qty = line.qty or 0.0
            subtotal = price_unit * qty
            disc_pct = line.discount or 0.0
            disc_amt = subtotal * disc_pct / 100.0
            net = line.price_subtotal_incl  # tax-included line total

            if pid not in prod_map:
                prod_map[pid] = {
                    'name': line.product_id.display_name,
                    'reference': line.product_id.default_code or '',
                    'unit': line.product_id.uom_id.name if line.product_id.uom_id else '',
                    'unit_price': price_unit,
                    'qty': 0.0,
                    'subtotal': 0.0,
                    'discount': disc_pct,
                    'discount_amt': 0.0,
                    'net_amount': 0.0,
                }
            prod_map[pid]['qty'] += qty
            prod_map[pid]['subtotal'] += subtotal
            prod_map[pid]['discount_amt'] += disc_amt
            prod_map[pid]['net_amount'] += net

        return sorted(prod_map.values(), key=lambda r: -r['net_amount'])

    # ------------------------------------------------------------------
    # Report data builder
    # ------------------------------------------------------------------

    def _get_report_data(self):
        date_from_str = f'{self.date_from} 00:00:00'
        date_to_str = f'{self.date_to} 23:59:59'

        # ---- fetch order lines ----
        domain = [
            ('order_id.date_order', '>=', date_from_str),
            ('order_id.date_order', '<=', date_to_str),
            ('order_id.state', '!=', 'draft'),
        ]
        if self.branch_ids:
            domain.append(('order_id.config_id', 'in', self.branch_ids.ids))

        lines = self.env['pos.order.line'].search(domain)

        # optional salesperson filter
        if self.salesperson_ids:
            sp_ids = self.salesperson_ids.ids
            lines = lines.filtered(
                lambda l: l.order_id.salesperson_id and l.order_id.salesperson_id.id in sp_ids
            )

        # optional internal-category filter
        if self.category_ids:
            cat_ids = self.category_ids.ids
            lines = lines.filtered(
                lambda l: l.product_id.categ_id
                and l.product_id.categ_id.id in cat_ids
            )

        # ---- branches to iterate ----
        if self.branch_ids:
            branches = self.branch_ids
        else:
            branches = lines.mapped('order_id.config_id')

        branch_records = []
        grand_qty = 0.0
        grand_subtotal = 0.0
        grand_net = 0.0
        summary_map = {}   # cross-branch: product name → totals

        for branch in branches:
            b_lines = lines.filtered(
                lambda l, bid=branch.id: l.order_id.config_id.id == bid
            )

            # ---- group lines by product category ----
            # Build a map: cat_id → (cat_name, [lines])
            cat_map = {}   # {cat_id_or_False: {'name': str, 'lines': list}}
            for line in b_lines:
                cat_id, cat_name = self._get_product_category(line)
                key = cat_id or False
                if key not in cat_map:
                    cat_map[key] = {'name': cat_name, 'lines': []}
                cat_map[key]['lines'].append(line)

            cat_records = []
            b_qty = b_subtotal = b_net = 0.0

            for cat_key, cat_info in cat_map.items():
                products = self._build_cat_products(cat_info['lines'])
                c_qty = sum(p['qty'] for p in products)
                c_sub = sum(p['subtotal'] for p in products)
                c_net = sum(p['net_amount'] for p in products)
                cat_records.append({
                    'category': cat_info['name'],
                    'products': products,
                    'cat_qty': c_qty,
                    'cat_subtotal': c_sub,
                    'cat_net': c_net,
                })
                b_qty += c_qty
                b_subtotal += c_sub
                b_net += c_net

            cat_records.sort(key=lambda r: -r['cat_net'])

            branch_records.append({
                'branch': branch.name,
                'category_records': cat_records,
                'branch_qty': b_qty,
                'branch_subtotal': b_subtotal,
                'branch_net': b_net,
            })

            # feed cross-branch summary
            for cat_rec in cat_records:
                for p in cat_rec['products']:
                    key = p['name']
                    if key not in summary_map:
                        summary_map[key] = {
                            'name': p['name'],
                            'reference': p['reference'],
                            'unit': p['unit'],
                            'qty': 0.0,
                            'subtotal': 0.0,
                            'net_amount': 0.0,
                        }
                    summary_map[key]['qty'] += p['qty']
                    summary_map[key]['subtotal'] += p['subtotal']
                    summary_map[key]['net_amount'] += p['net_amount']

            grand_qty += b_qty
            grand_subtotal += b_subtotal
            grand_net += b_net

        branch_records.sort(key=lambda r: -r['branch_net'])
        product_summary = sorted(summary_map.values(), key=lambda r: -r['net_amount'])

        return {
            'date_from': self.date_from.strftime('%Y-%m-%d'),
            'date_to': self.date_to.strftime('%Y-%m-%d'),
            'branch_records': branch_records,
            'product_summary': product_summary,
            'grand_qty': grand_qty,
            'grand_subtotal': grand_subtotal,
            'grand_net': grand_net,
        }

    def action_print_report(self):
        return self.env.ref(
            'pos_salesperson_report.action_report_pos_product_pdf'
        ).report_action(self)
