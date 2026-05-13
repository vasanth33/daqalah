{
    "name": "Advanced Sale Order Round Off",
    "summary": "Flexible round-off handling on Sale Orders with manual and automatic modes.",
    "version": "18.0.1.0.0",
    "category": "Sales",
    'author': 'Onestone Software',
    'company': 'Onestone Software LLP',
    'maintainer': 'Onestone Software LLP',
    'website': "http://onestone.co.in",
    "depends": ["sale"],
    "data": [
        "security/ir.model.access.csv",
        "views/res_company_view.xml",
        "views/res_config_settings_view.xml",
        "views/sale_order_view.xml",
        "wizard/roundoff_wizard_view.xml"
    ],
    'images': ['static/description/banner.jpg'],
    'price': '13.50',
    'currency': 'USD',
    "application": False,
    "installable": True,
    "license": "LGPL-3"
}
