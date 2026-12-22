# Copyright 2026 Waran
# Derived from mis_template_financial_report
# Copyright 2020 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase

LABELS = {
    "revenue": "Revenue",
    "cogs": "Cost of goods sold",
    "gross_profit": "Gross profit",
    "opex": "Operating expenses (OpEx)",
    "other_op_income": "Other operating income",
    "other_op_expense": "Other operating expenses",
    "ebit": "Operating profit (EBIT)",
    "interest_income": "Interest income",
    "interest_expense": "Interest expense",
    "other_nonop": "Other non-operating gains/(losses)",
    "profit_before_tax": "Profit before tax",
    "income_tax": "Income tax",
    "net_profit": "Net profit / loss",
}


class TestWaranMisPlV2(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.journal = cls.env["account.journal"].search(
            [
                ("type", "=", "general"),
                ("company_id", "=", cls.company.id),
            ],
            limit=1,
        )
        if not cls.journal:
            cls.journal = cls.env["account.journal"].create(
                {
                    "name": "P&L V2 Test Journal",
                    "code": "PLV2",
                    "type": "general",
                    "company_id": cls.company.id,
                }
            )

    def _account(self, code, name, account_type, bucket=False):
        return self.env["account.account"].create(
            {
                "name": name,
                "code": code,
                "account_type": account_type,
                "waran_pl_v2_bucket": bucket,
            }
        )

    def _move(self, lines, date="2026-06-15", post=True):
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": date,
                "journal_id": self.journal.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "account_id": account.id,
                            "name": label,
                            "debit": debit,
                            "credit": credit,
                        },
                    )
                    for account, label, debit, credit in lines
                ],
            }
        )
        if post:
            move.action_post()
        return move

    def _instance(self):
        return self.env["mis.report.instance"].create(
            {
                "name": "P&L V2 test",
                "report_id": self.env.ref("waran_mis_pl_v2.report_pl_v2").id,
                "target_move": "posted",
                "period_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "2026",
                            "mode": "fix",
                            "manual_date_from": "2026-01-01",
                            "manual_date_to": "2026-12-31",
                        },
                    )
                ],
            }
        )

    def _values(self, instance):
        result = instance.compute()
        by_label = {}
        for row in result["body"]:
            if row["label"] in LABELS.values():
                cell = row["cells"][0] if row["cells"] else {}
                by_label[row["label"]] = cell.get("val")
        return {
            key: float(by_label.get(label) or 0.0)
            for key, label in LABELS.items()
        }

    def test_fixture_calculations(self):
        revenue = self._account("400000", "Revenue", "income")
        other_income = self._account("490000", "Other operating income", "income_other")
        cogs = self._account("500000", "Cost of goods sold", "expense_direct_cost")
        rent = self._account("600000", "Rent expense", "expense")
        depreciation = self._account(
            "680000", "Depreciation", "expense_depreciation"
        )
        interest = self._account(
            "670000", "Interest expense", "expense", bucket="interest_expense"
        )
        tax = self._account("690000", "Income tax", "expense", bucket="income_tax")
        cash = self._account("100000", "Bank", "asset_cash")
        self._move(
            [
                (revenue, "Revenue", 0, 115000),
                (other_income, "Other operating income", 0, 500),
                (cogs, "Cost of goods sold", 60000, 0),
                (rent, "Rent", 18000, 0),
                (depreciation, "Depreciation", 6000, 0),
                (interest, "Interest expense", 1500, 0),
                (tax, "Income tax", 6000, 0),
                (cash, "Bank", 24000, 0),
            ]
        )
        vals = self._values(self._instance())
        self.assertAlmostEqual(vals["revenue"], 115000)
        self.assertAlmostEqual(vals["cogs"], 60000)
        self.assertAlmostEqual(vals["gross_profit"], 55000)
        self.assertAlmostEqual(vals["opex"], 24000)
        self.assertAlmostEqual(vals["other_op_income"], 500)
        self.assertAlmostEqual(vals["ebit"], 31500)
        self.assertAlmostEqual(vals["interest_expense"], 1500)
        self.assertAlmostEqual(vals["profit_before_tax"], 30000)
        self.assertAlmostEqual(vals["income_tax"], 6000)
        self.assertAlmostEqual(vals["net_profit"], 24000)

    def test_loss(self):
        revenue = self._account("401000", "Revenue", "income")
        cogs = self._account("501000", "Cost of goods sold", "expense_direct_cost")
        opex = self._account("601000", "Operating expense", "expense")
        cash = self._account("101000", "Bank", "asset_cash")
        self._move(
            [
                (revenue, "Revenue", 0, 1000),
                (cogs, "Cost of goods sold", 1500, 0),
                (opex, "Operating expense", 200, 0),
                (cash, "Bank", 0, 700),
            ]
        )
        vals = self._values(self._instance())
        self.assertAlmostEqual(vals["revenue"], 1000)
        self.assertAlmostEqual(vals["cogs"], 1500)
        self.assertAlmostEqual(vals["gross_profit"], -500)
        self.assertAlmostEqual(vals["opex"], 200)
        self.assertAlmostEqual(vals["ebit"], -700)
        self.assertAlmostEqual(vals["profit_before_tax"], -700)
        self.assertAlmostEqual(vals["net_profit"], -700)

    def test_explicit_mapping_is_exclusive(self):
        unmapped_income = self._account("402000", "Sales", "income")
        explicit_revenue = self._account(
            "403000", "Sales mapped to revenue", "income", bucket="revenue"
        )
        explicit_other_income = self._account(
            "492000", "Other income mapped", "income", bucket="other_op_income"
        )
        explicit_cogs = self._account(
            "502000", "COGS mapped", "expense", bucket="cogs"
        )
        cash = self._account("102000", "Bank", "asset_cash")
        self._move(
            [
                (unmapped_income, "Sales", 0, 1000),
                (explicit_revenue, "Sales mapped", 0, 2000),
                (explicit_other_income, "Other income mapped", 0, 300),
                (explicit_cogs, "COGS mapped", 400, 0),
                (cash, "Bank", 2900, 0),
            ]
        )
        vals = self._values(self._instance())
        self.assertAlmostEqual(vals["revenue"], 3000)
        self.assertAlmostEqual(vals["cogs"], 400)
        self.assertAlmostEqual(vals["other_op_income"], 300)
        self.assertAlmostEqual(vals["opex"], 0)
        self.assertAlmostEqual(vals["gross_profit"], 2600)
        self.assertAlmostEqual(vals["ebit"], 2900)

    def test_explicit_mapping_signs(self):
        interest_income = self._account(
            "410000", "Interest income", "income", bucket="interest_income"
        )
        interest_expense = self._account(
            "671000", "Interest expense", "expense", bucket="interest_expense"
        )
        nonop_gain = self._account(
            "495000", "Non-operating gain", "income", bucket="other_nonop"
        )
        nonop_loss = self._account(
            "505000", "Non-operating loss", "expense", bucket="other_nonop"
        )
        other_op_expense = self._account(
            "605000", "Other operating expense", "expense", bucket="other_op_expense"
        )
        cash = self._account("103000", "Bank", "asset_cash")
        self._move(
            [
                (interest_income, "Interest income", 0, 200),
                (interest_expense, "Interest expense", 700, 0),
                (nonop_gain, "Non-operating gain", 0, 500),
                (nonop_loss, "Non-operating loss", 150, 0),
                (other_op_expense, "Other operating expense", 100, 0),
                (cash, "Bank", 0, 250),
            ]
        )
        vals = self._values(self._instance())
        self.assertAlmostEqual(vals["interest_income"], 200)
        self.assertAlmostEqual(vals["interest_expense"], 700)
        self.assertAlmostEqual(vals["other_nonop"], 350)
        self.assertAlmostEqual(vals["other_op_expense"], 100)
        self.assertAlmostEqual(vals["ebit"], -100)
        self.assertAlmostEqual(vals["profit_before_tax"], -250)
        self.assertAlmostEqual(vals["net_profit"], -250)

    def test_invalid_balance_sheet_mapping_constraints(self):
        asset = self._account("199900", "Test asset", "asset_current")
        with self.assertRaises(ValidationError):
            asset.write({"waran_pl_v2_bucket": "revenue"})
        with self.assertRaises(ValidationError):
            self.env["account.account"].create(
                {
                    "name": "Mapped asset",
                    "code": "199901",
                    "account_type": "asset_current",
                    "waran_pl_v2_bucket": "revenue",
                }
            )
        expense = self._account(
            "599900", "Mapped expense", "expense", bucket="cogs"
        )
        with self.assertRaises(ValidationError):
            expense.write({"account_type": "asset_current"})
        self.assertEqual(expense.waran_pl_v2_bucket, "cogs")

    def test_posted_scope_follows_instance(self):
        revenue = self._account("404000", "Revenue", "income")
        cash = self._account("104000", "Bank", "asset_cash")
        self._move(
            [
                (revenue, "Posted revenue", 0, 100),
                (cash, "Bank", 100, 0),
            ],
            date="2026-06-15",
            post=True,
        )
        self._move(
            [
                (revenue, "Draft revenue", 0, 50),
                (cash, "Bank", 50, 0),
            ],
            date="2026-06-16",
            post=False,
        )
        instance = self._instance()
        self.assertAlmostEqual(self._values(instance)["revenue"], 100)
        instance.target_move = "all"
        self.assertAlmostEqual(self._values(instance)["revenue"], 150)

    def test_upstream_reports_unchanged_and_v2_distinct(self):
        pl = self.env.ref("mis_template_financial_report.report_pl")
        bs = self.env.ref("mis_template_financial_report.report_bs")
        v2 = self.env.ref("waran_mis_pl_v2.report_pl_v2")
        self.assertNotEqual(pl.id, v2.id)
        self.assertNotEqual(bs.id, v2.id)
        self.assertEqual(pl.name, "Profit & Loss")
        self.assertEqual(
            set(pl.kpi_ids.mapped("name")), {"profit", "loss", "pl_to_report"}
        )
        pl_expressions = {kpi.name: kpi.expression for kpi in pl.kpi_ids}
        self.assertEqual(
            pl_expressions["profit"], "-balp[('account_type', 'like', 'income%')][]"
        )
        self.assertEqual(
            pl_expressions["loss"], "balp[('account_type', 'like', 'expense%')][]"
        )
        self.assertEqual(pl_expressions["pl_to_report"], "profit - loss")
        self.assertTrue(
            {"assets", "liability", "equity", "pl"}.issubset(
                set(bs.kpi_ids.mapped("name"))
            )
        )
        self.assertEqual(
            set(v2.kpi_ids.mapped("name")),
            set(LABELS),
        )
        self.assertIn("waran_pl_v2_bucket", self.env["account.account"]._fields)
        view = self.env.ref("waran_mis_pl_v2.view_account_form_waran_pl_v2")
        self.assertIn("waran_pl_v2_bucket", view.arch_db)
