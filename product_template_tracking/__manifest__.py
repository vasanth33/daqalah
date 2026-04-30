{
    'name': 'Product Template Full Tracking',
    'version': '18.0.1.0.0',
    'category': 'Inventory/Products',
    'summary': 'Enable chatter tracking on all product.template fields',
    'description': """
        Adds tracking=True to all major fields of product.template so that
        any change is recorded in the product chatter log.
    """,
    'author': 'Chef Pixel',
    'depends': [
        'product',
        'stock',
        'purchase',
        'sale_management',
        'account',
    ],
    'data': [
        'views/product_template_views.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
