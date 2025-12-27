{
    'name': 'Custom Manufacturing & Delivery',
    'version': '18.0.1.0.0',
    'category': 'Manufacturing',
    'summary': 'Custom state fields for MRP and Delivery management',
    'description': """
        - Override MRP Production state field
        - Custom Delivery menu with filtered views
    """,
    'depends': ['mrp', 'stock','mrp_finished_products'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/mrp_production_views.xml',
        'views/stock_picking_views.xml',
        'views/menu_views.xml',
        'wizard/tailoring_wizard_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}