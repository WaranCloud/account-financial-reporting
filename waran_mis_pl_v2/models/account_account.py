# Copyright 2026 Waran
# Derived from mis_template_financial_report
# Copyright 2020 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

PL_V2_BUCKETS = [
    ("revenue", "Revenue"),
    ("cogs", "Cost of goods sold"),
    ("opex", "Operating expenses (including depreciation)"),
    ("other_op_income", "Other operating income"),
    ("other_op_expense", "Other operating expenses"),
    ("interest_income", "Interest income"),
    ("interest_expense", "Interest expense"),
    ("other_nonop", "Other non-operating gains/(losses)"),
    ("income_tax", "Income tax"),
]

# Odoo 19 account types that belong to profit and loss.
PL_V2_ACCOUNT_TYPES = {
    "income",
    "income_other",
    "expense",
    "expense_other",
    "expense_depreciation",
    "expense_direct_cost",
}


class AccountAccount(models.Model):
    _inherit = "account.account"

    waran_pl_v2_bucket = fields.Selection(
        selection=PL_V2_BUCKETS,
        string="P&L V2 bucket",
        help="Optional explicit bucket for the Profit & Loss V2 MIS report. "
        "When set, this overrides the account type default and removes the "
        "account from every default bucket. Unmapped accounts use only their "
        "account type defaults.",
    )

    @api.constrains("waran_pl_v2_bucket", "account_type")
    def _check_waran_pl_v2_bucket_account_type(self):
        for account in self:
            if (
                account.waran_pl_v2_bucket
                and account.account_type not in PL_V2_ACCOUNT_TYPES
            ):
                raise ValidationError(
                    self.env._(
                        "Account %(account)s has type %(account_type)s. "
                        "A P&L V2 bucket can only be set on profit and loss "
                        "accounts.",
                        account=account.display_name,
                        account_type=account.account_type,
                    )
                )
