{
    'name': 'Tailor Production Report',
    'version': '18.0.1.0.0',
    'category': 'Manufacturing',
    'summary': 'Generate Tailor Production Reports from Excel Template',
    'description': """
        This module generates tailor production reports by:
        - Reading an Excel template
        - Fetching data from mrp.finished.line
        - Calculating values based on predefined formulas
        - Generating Excel reports with date range filtering
    """,
    'author': 'Your Company',
    'depends': ['base', 'mrp','custom_manufacturing_delivery'],
    'data': [
        'security/ir.model.access.csv',
        'wizard/tailor_production_wizard_view.xml',
        'report/tailor_production_report.xml',
    ],
    'external_dependencies': {
        'python': ['openpyxl'],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}