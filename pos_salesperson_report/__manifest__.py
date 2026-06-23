{
    'name': 'POS Salesperson Report',
    'version': '18.0.3.0.0',
    'category': 'Point of Sale',
    'summary': 'POS Reports: Branch/Salesperson Sales & Product Sold with Date Range',
    'description': """
        POS Reports — Branch, Salesperson & Product Sold
        ==================================================
        1. Salesperson / Branch Sales Report
           - Filter by date range, branch, salesperson
           - Branch-wise breakdown with cash/bank split
           - Salesperson breakdown per branch + cross-branch summary

        2. Product Sold Report
           - Filter by date range, branch, POS category
           - Branch → Category → Product drill-down
           - Qty, Unit Price, Subtotal, Discount, Net Amount
           - Cross-branch product summary with grand totals
    """,
    'depends': ['point_of_sale', 'web'],
    'data': [
        'security/ir.model.access.csv',
        'views/pos_salesperson_report_views.xml',
        'views/pos_product_report_views.xml',
        'report/pos_salesperson_report_templates.xml',
        'report/pos_product_report_templates.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
