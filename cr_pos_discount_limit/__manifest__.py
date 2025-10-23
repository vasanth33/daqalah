# -*- coding: utf-8 -*-
# Part of Creyox technologies.

{
    "name": "POS Discount Limit",
    "summary": """POS Discount Limit""",
    "description": """
        Discount Limit, 
        POS Discount Limit,
    """,
    "category": "Point of Sale",
    "author": "Creyox Technologies",
    "website": "https://creyox.com",
    "depends": ["base", "pos_hr", "point_of_sale", "hr", "pos_discount"],
    "version": "18.0",
    "price": "25.0",
    "currency": "USD",
    "license": "OPL-1",
    "images": ["static/description/banner.png"],
    "data": [
        "views/res_users_view.xml",
        "views/pos_category_view.xml",
        "views/product_view.xml",
        "views/pos_config_settings_views.xml",
        'report/discount_report_views.xml',
        'report/discount_report_templates.xml',
        'views/pos_discount_wizard_views.xml',
    ],
    "assets": {
        "point_of_sale._assets_pos": [
            "cr_pos_discount_limit/static/src/js/discount.js",
        ],
    },
    "installable": True,
    "application": True,
    "auto_install": False,
}
