# -*- coding: utf-8 -*-
{
    "name": "Allocate Existing Payment to Multiple Invoices",
    "version": "18.0.1.0.0",
    "summary": "Allocate an already posted customer payment across multiple customer invoices (manual allocation).",
    "category": "Accounting/Accounting",
    "author": "Your Company",
    "website": "",
    "license": "LGPL-3",
    "depends": ["account"],
    "data": [
        "security/ir.model.access.csv",
        "wizard/allocate_payment_wizard_views.xml",
        "views/account_payment_views.xml",
    ],
    "installable": True,
    "application": False,
}
