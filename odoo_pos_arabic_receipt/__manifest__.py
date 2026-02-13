# -*- coding: utf-8 -*-
#################################################################################
# Author      : CFIS (<https://www.cfis.store/>)
# Copyright(c): 2017-Present CFIS.
# All Rights Reserved.
#
#
#
# This program is copyright property of the author mentioned above.
# You can`t redistribute it and/or modify it.
#
#
# You should have received a copy of the License along with this program.
# If not, see <https://www.cfis.store/>
#################################################################################

{
    "name": "POS Arabic Receipt | POS Saudi Arabic Receipt | Arabic POS Receipt | Barcode on POS Receipt",
    "summary": """
        This module extends the Odoo POS features by showing order receipt in an arabic format suitable for print purposes.
    """,
    'version': '18.0.1.0.0',
    "description": """
        This module extends the Odoo POS features by showing order receipt in an arabic format suitable for print purposes.
    """,
    "author": "CFIS",
    "maintainer": "CFIS",
    "license" :  "Other proprietary",
    "website": "https://www.cfis.store",
    "images": ["images/odoo_pos_arabic_receipt.png"],
    "category": "Point of Sale",
    "depends": [
        "base",
        "point_of_sale",
    ],
    "data": [
        "views/pos_config_view.xml",
        "views/res_company_views.xml",
        # "views/res_partner_views.xml",
        "views/res_users_views.xml",
        "views/product_product_views.xml",
    ],
    "assets": {
       'point_of_sale._assets_pos': [
           "/odoo_pos_arabic_receipt/static/src/lib/*.*",
            "/odoo_pos_arabic_receipt/static/src/js/*.*",
        ],        
    },
    "installable": True,
    "application": True,
    "price"                 :  20.00,
    "currency"              :  "EUR",
    "pre_init_hook"         :  "pre_init_check",
}
