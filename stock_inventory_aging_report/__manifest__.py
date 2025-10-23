{
    "name": "Stock Inventory Aging Report",
    "version": "18.0",
    "category": "Inventory/Reporting",
    "summary": "Inventory Aging Report (0-30, 30-60, 60-90, 90+ days) with values and exports",
    "description": "Inventory Aging Report with filters by company, warehouse location, and products. Shows quantities and values per aging bucket and supports Excel/PDF export with totals.",
    "author": "Custom Dev",
    "depends": ["stock", "product"],
    "data": [
        "security/ir.model.access.csv",
        "views/stock_inventory_aging_wizard_views.xml"
    ],
    "installable": True,
    "application": False
}
