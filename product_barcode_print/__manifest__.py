{
    'name': 'Product Barcode Print',
    'version': '18.0.2.0.0',
    'summary': 'Print custom barcode label (3.8cm x 2.5cm) from Product Template',
    'author': 'Custom',
    'category': 'Inventory',
    'depends': ['product'],
    'data': [
        'report/report_product_barcode.xml',
        'views/product_template_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
