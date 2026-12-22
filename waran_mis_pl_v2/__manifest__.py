# Copyright 2026 Waran
# Derived from mis_template_financial_report
# Copyright 2020 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "Waran Profit & Loss V2 MIS template",
    "version": "19.0.1.0.1",
    "license": "AGPL-3",
    "author": "Waran",
    "website": "https://github.com/OCA/account-financial-reporting",
    "category": "Accounting/Accounting",
    "summary": "Separate P&L V2 template with explicit account buckets",
    "depends": ["account", "mis_builder", "mis_template_financial_report"],
    "data": [
        "data/mis_report.xml",
        "views/account_account_views.xml",
    ],
    "installable": True,
}
