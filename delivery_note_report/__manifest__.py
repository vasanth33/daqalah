{
    'name': 'Delivery Note Report',
    'version': '18.0.1.0.0',
    'summary': 'Custom Delivery Note combining SO, MO and Picking details (Kandura workflow)',
    'description': 'Delivery Note report pulling fields from Sale Order, Manufacturing Order and Stock Picking. Adds driver, received_by and checked_by fields.',
    'category': 'Warehouse/Inventory',
    'author': 'Vasanth',
    'depends': ['stock','sale','mrp','mrp_finished_products'],
    'data': [
        'security/ir.model.access.csv',
        'views/stock_picking_views.xml',
        'report/delivery_note_report.xml',
        'report/delivery_note_template.xml',
        'report/stock_delivery_inherit.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
