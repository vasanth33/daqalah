{
    'name': 'CodeOx Daqalah Enhancements',
    'version': '18.0.1.0.0',
    'category': 'Manufacturing',
    'summary': 'Daily sales return fix, order pause, master/tailor in manufacturing, Product Sold Excel',
    'description': """
CODE-OX Technologies - Daqalah enhancements (SOW 1)
====================================================
Everything is in this module, the existing Daqalah modules are not changed:

1. Daily Sales Report: a return (credit note) is reported once, on the day it was refunded,
   and is deducted once from the cash/card totals and from the salesperson.
2. Pause / resume manufacturing orders (reason, blocks, sale order shows "Paused"),
   refund of a paused or cancelled order allowed to the administrator only.
3. Master name and tailors in the manufacturing order list, search and group by.
4. Product Sold report downloadable as Excel.

Install this module to activate the changes, uninstall it to go back to the old behaviour.
    """,
    'author': 'CODE-OX Technologies',
    'license': 'LGPL-3',
    'depends': [
        'mrp',
        'stock',
        'sale',
        'account',
        'point_of_sale',
        'daily_sales_xlsx',
        'pos_salesperson_report',
        'mrp_finished_products',
        'custom_manufacturing_delivery',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/mrp_production_views.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
        'views/codeox_receipt_short_wizard_views.xml',
        'views/codeox_transfer_menus.xml',
        'views/mrp_pause_wizard_views.xml',
        'views/pos_product_report_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
