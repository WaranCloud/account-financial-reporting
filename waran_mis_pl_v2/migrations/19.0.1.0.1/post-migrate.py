# Copyright 2026 Waran
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """Apply title and label changes to records loaded with noupdate=1."""
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    report = env.ref("waran_mis_pl_v2.report_pl_v2")
    report.write(
        {
            "name": "Profit & Loss (V2)",
            "description": "Profit & Loss statement",
        }
    )
    labels = {
        "kpi_opex": "Operating expenses (OpEx)",
        "kpi_ebit": "Operating profit (EBIT)",
        "kpi_net_profit": "Net profit / loss",
    }
    for xmlid, label in labels.items():
        kpi = env.ref(f"waran_mis_pl_v2.{xmlid}")
        kpi.write({"description": label})
    old_name = "Profit & Loss V2 — FY 2026"
    new_name = "Profit & Loss (V2) — FY 2026"
    instances = env["mis.report.instance"].search(
        [("report_id", "=", report.id), ("name", "=", old_name)]
    )
    instances.write({"name": new_name})
