{
    'name': 'POS Salesperson Report',
    'version': '18.0.1.0.0',
    'category': 'Point of Sale',
    'summary': 'POS Sales Report by Salesperson',
    'description': """
        POS Salesperson Sales Report
        =============================
        - Sales report grouped by salesperson
        - Payment details (Bank/Cash)
        - Date-wise filtering
        - Export to PDF
    """,
    'depends': ['point_of_sale', 'web'],
    'data': [
        'security/ir.model.access.csv',
        'views/pos_salesperson_report_views.xml',
        'report/pos_salesperson_report_templates.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
