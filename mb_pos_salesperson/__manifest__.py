# -----------------------------------------------------------------------------
# Manifest file for the POS Salesperson module.
# 
# IMPORTANT:
# - Do not modify this file or change the order of its fields.
# - Unauthorized copying or modification is strictly prohibited.
# - For support or customization, contact Mostafa Badr (mostafabadrhafez@gmail.com).
# - Any unauthorized changes may result in build failures or unexpected issues.
# This module has been customized by Mostafa Badr (mostafabadrhafez@gmail.com).
# -----------------------------------------------------------------------------
{
    "name": "MB POS Salesperson",
    "version": "18.0.1.0.0",
    "summary": "Select salesperson (hr.employee) on POS order and report",
    "category": "Point of Sale",
    "author": "Mostafa Badr",
    "email": "mostafabadrhafez@gmail.com",
    "sequence": 1,
    "price": 23.99,
    "currency": "USD",
    "depends": ["point_of_sale", "hr",'mrp_finished_products'],
    "data": [
        "views/pos_order_views.xml",
        "views/pos_config_views.xml",
    ],
    "qweb": [
        "mb_pos_salesperson/static/src/xml/salesperson_button.xml",
    ],
    "assets": {
        "point_of_sale._assets_pos": [
            "mb_pos_salesperson/static/src/overrides/**/*.js",
            "mb_pos_salesperson/static/src/xml/salesperson_button.xml",
        ],
    },
    "license": "OPL-1",
    "installable": True,
    "application": True,
    "images": ["static/description/icon.png"],
}
