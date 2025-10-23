{
    "name": "Daily Sales Report",
    "version": "18.0.1.0.0",
    "summary": "Excel report for daily sales: POS, POS payments against SO, and Accounting customer payments",
    "author": "Vasanth",
    "license": "LGPL-3",
    "depends": [
        "base",
        "report_xlsx",
        "point_of_sale",
        "sale_management",
        "account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "wizard/daily_sales_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
}
