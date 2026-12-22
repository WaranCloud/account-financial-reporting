#!/usr/bin/env python3
# Copyright 2026 Waran
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Offline consistency checks for waran_mis_pl_v2 (stdlib only).

This evaluates the XML MIS expressions against an in-memory fixture using the
same balp (debit - credit) semantics as mis_builder. It does not replace the
Odoo TransactionCase tests; it only catches XML/expression/arithmetic errors
when an Odoo runtime is not available.
"""

import ast
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MODULE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = MODULE_DIR.parent

EXPECTED_KPIS = {
    "revenue",
    "cogs",
    "gross_profit",
    "opex",
    "other_op_income",
    "other_op_expense",
    "ebit",
    "interest_income",
    "interest_expense",
    "other_nonop",
    "profit_before_tax",
    "income_tax",
    "net_profit",
}
EXPECTED_BUCKETS = {
    "revenue",
    "cogs",
    "opex",
    "other_op_income",
    "other_op_expense",
    "interest_income",
    "interest_expense",
    "other_nonop",
    "income_tax",
}
PL_TYPES = {
    "income",
    "income_other",
    "expense",
    "expense_other",
    "expense_depreciation",
    "expense_direct_cost",
}
BS_TYPES = {
    "asset_receivable",
    "asset_cash",
    "asset_current",
    "asset_non_current",
    "asset_prepayments",
    "asset_fixed",
    "liability_payable",
    "liability_credit_card",
    "liability_current",
    "liability_non_current",
    "equity",
    "equity_unaffected",
    "off_balance",
}
VAR_RE = re.compile(r"balp\[([^\]]*)\]\[([^\]]*)\]")
ALLOWED_FIELDS = {"account_type", "waran_pl_v2_bucket"}


class OfflineFailure(Exception):
    pass


def require(condition, message):
    if not condition:
        raise OfflineFailure(message)


def account(code, account_type, debit=0, credit=0, bucket=False):
    return {
        "code": code,
        "account_type": account_type,
        "waran_pl_v2_bucket": bucket,
        "debit": debit,
        "credit": credit,
    }


def _load_kpis():
    tree = ET.parse(MODULE_DIR / "data" / "mis_report.xml")
    root = tree.getroot()
    data = root.find("data")
    require(data is not None, "missing <data> element")
    require(data.get("noupdate") == "1", "data records must be noupdate=1")
    reports = []
    kpis = {}
    for record in data.findall("record"):
        record_id = record.get("id")
        model = record.get("model")
        fields = {
            child.get("name"): (
                (child.text or "").strip() or child.get("ref") or ""
            )
            for child in record.findall("field")
        }
        if model == "mis.report":
            reports.append((record_id, fields))
        elif model == "mis.report.kpi":
            require(
                fields.get("report_id") == "report_pl_v2",
                f"KPI {record_id} must belong to report_pl_v2",
            )
            kpis[fields["name"]] = fields["expression"]
    require(len(reports) == 1, "expected exactly one new MIS report")
    require(reports[0][0] == "report_pl_v2", "new report id must be report_pl_v2")
    require(reports[0][1].get("name") == "Profit & Loss (V2)", "unexpected report name")
    require(set(kpis) == EXPECTED_KPIS, f"unexpected KPI set: {sorted(kpis)}")
    return kpis


def _parse_domain(inner):
    require(inner.strip(), "empty account domain")
    try:
        domain = ast.literal_eval("[" + inner + "]")
    except (SyntaxError, ValueError) as exc:
        raise OfflineFailure(f"invalid account domain {inner!r}: {exc}") from exc
    require(isinstance(domain, list) and domain, f"empty domain {inner!r}")
    for term in domain:
        require(
            isinstance(term, tuple) and len(term) == 3,
            f"domain term must be 3-tuple: {term!r}",
        )
        field, op, _value = term
        require(field in ALLOWED_FIELDS, f"unexpected domain field {field!r}")
        require(op in ("=", "in"), f"unexpected domain operator {op!r}")
    return domain


def _matches(acc, domain):
    for field, op, value in domain:
        actual = acc[field]
        if op == "=":
            if actual != value:
                return False
        elif op == "in":
            if actual not in value:
                return False
    return True


def _eval_expression(expr, kpis, accounts, values):
    def replace_var(match):
        inner, move_line_domain = match.groups()
        require(
            move_line_domain.strip() == "",
            f"move line domain must be empty in {expr!r}",
        )
        domain = _parse_domain(inner)
        total = sum(
            acc["debit"] - acc["credit"] for acc in accounts if _matches(acc, domain)
        )
        return repr(float(total))

    rendered = VAR_RE.sub(replace_var, expr)
    require("balp[" not in rendered, f"unparsed balp in {expr!r}")
    tree = ast.parse(rendered, mode="eval")

    def eval_node(node):
        if isinstance(node, ast.Expression):
            return eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -eval_node(node.operand)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd):
            return eval_node(node.operand)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            left = eval_node(node.left)
            right = eval_node(node.right)
            return left + right if isinstance(node.op, ast.Add) else left - right
        if isinstance(node, ast.Name):
            require(
                node.id in kpis, f"unknown KPI reference {node.id!r} in {expr!r}"
            )
            if node.id not in values:
                values[node.id] = _eval_expression(
                    kpis[node.id], kpis, accounts, values
                )
            return values[node.id]
        raise OfflineFailure(f"unsupported expression node in {expr!r}: {node!r}")

    return eval_node(tree)


def evaluate(kpis, accounts):
    values = {}
    for name in kpis:
        if name not in values:
            values[name] = _eval_expression(kpis[name], kpis, accounts, values)
    return values


def assert_values(values, expected):
    for name, wanted in expected.items():
        got = values[name]
        require(
            abs(got - wanted) < 1e-6,
            f"{name}: expected {wanted}, got {got}",
        )


def check_expressions(kpis):
    for name, expr in kpis.items():
        for match in VAR_RE.finditer(expr):
            inner, move_line_domain = match.groups()
            require(
                move_line_domain.strip() == "",
                f"{name}: move line domain must be empty",
            )
            _parse_domain(inner)
            require(
                "]" not in inner,
                f"{name}: account domain contains nested ']' which breaks MIS parsing",
            )
    for name in ("revenue", "cogs", "opex", "other_op_income"):
        require(
            "('waran_pl_v2_bucket', '=', False)" in kpis[name],
            f"{name}: default bucket must exclude explicitly mapped accounts",
        )
        require(
            "'account_type'" in kpis[name],
            f"{name}: default bucket must use account_type",
        )
    for bucket in (
        "revenue",
        "cogs",
        "opex",
        "other_op_income",
        "other_op_expense",
        "interest_income",
        "interest_expense",
        "other_nonop",
        "income_tax",
    ):
        require(
            any(f"('waran_pl_v2_bucket', '=', '{bucket}')" in expr
                for expr in kpis.values()),
            f"no KPI expression consumes explicit bucket {bucket}",
        )


def check_fixture(kpis):
    check_expressions(kpis)
    # Sample fixture: 115000 - 60000 = 55000 gross; opex 18000 + 6000 depreciation
    # = 24000; EBIT 55000 - 24000 + 500 other op income = 31500;
    # 31500 - 1500 interest = 30000 pretax; 6000 tax; net 24000.
    accounts = [
        account("400000", "income", credit=115000),
        account("490000", "income_other", credit=500),
        account("500000", "expense_direct_cost", debit=60000),
        account("600000", "expense", debit=18000),
        account("680000", "expense_depreciation", debit=6000),
        account("670000", "expense", debit=1500, bucket="interest_expense"),
        account("690000", "expense", debit=6000, bucket="income_tax"),
        account("100000", "asset_cash", debit=24000),
    ]
    debit = sum(a["debit"] for a in accounts)
    credit = sum(a["credit"] for a in accounts)
    require(debit == credit, f"fixture not balanced: {debit} != {credit}")
    values = evaluate(kpis, accounts)
    assert_values(
        values,
        {
            "revenue": 115000,
            "cogs": 60000,
            "gross_profit": 55000,
            "opex": 24000,
            "other_op_income": 500,
            "other_op_expense": 0,
            "ebit": 31500,
            "interest_income": 0,
            "interest_expense": 1500,
            "other_nonop": 0,
            "profit_before_tax": 30000,
            "income_tax": 6000,
            "net_profit": 24000,
        },
    )

    loss_accounts = [
        account("401000", "income", credit=1000),
        account("501000", "expense_direct_cost", debit=1500),
        account("601000", "expense", debit=200),
        account("101000", "asset_cash", credit=700),
    ]
    assert_values(
        evaluate(kpis, loss_accounts),
        {
            "revenue": 1000,
            "cogs": 1500,
            "gross_profit": -500,
            "opex": 200,
            "ebit": -700,
            "profit_before_tax": -700,
            "net_profit": -700,
        },
    )

    exclusive_accounts = [
        account("402000", "income", credit=1000),
        account("403000", "income", credit=2000, bucket="revenue"),
        account("492000", "income", credit=300, bucket="other_op_income"),
        account("502000", "expense", debit=400, bucket="cogs"),
        account("102000", "asset_cash", debit=2900),
    ]
    assert_values(
        evaluate(kpis, exclusive_accounts),
        {
            "revenue": 3000,
            "cogs": 400,
            "other_op_income": 300,
            "opex": 0,
            "gross_profit": 2600,
            "ebit": 2900,
        },
    )

    signs_accounts = [
        account("410000", "income", credit=200, bucket="interest_income"),
        account("671000", "expense", debit=700, bucket="interest_expense"),
        account("495000", "income", credit=500, bucket="other_nonop"),
        account("505000", "expense", debit=150, bucket="other_nonop"),
        account("605000", "expense", debit=100, bucket="other_op_expense"),
        account("103000", "asset_cash", credit=250),
    ]
    assert_values(
        evaluate(kpis, signs_accounts),
        {
            "interest_income": 200,
            "interest_expense": 700,
            "other_nonop": 350,
            "other_op_expense": 100,
            "ebit": -100,
            "profit_before_tax": -250,
            "net_profit": -250,
        },
    )


def _module_literals(path, names):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id in names:
                found[target.id] = ast.literal_eval(node.value)
    return found


def check_python_and_views():
    for path in MODULE_DIR.rglob("*.py"):
        compile(path.read_text(encoding="utf-8"), str(path), "exec")

    literals = _module_literals(
        MODULE_DIR / "models" / "account_account.py",
        {"PL_V2_BUCKETS", "PL_V2_ACCOUNT_TYPES"},
    )
    buckets = {key for key, _label in literals.get("PL_V2_BUCKETS", [])}
    require(buckets == EXPECTED_BUCKETS, f"bucket selection mismatch: {sorted(buckets)}")
    types = literals.get("PL_V2_ACCOUNT_TYPES")
    require(types == PL_TYPES, f"P&L account type set mismatch: {sorted(types or [])}")
    require(not (types & BS_TYPES), "balance sheet account types must not be allowed")

    model_source = (MODULE_DIR / "models" / "account_account.py").read_text(
        encoding="utf-8"
    )
    require(
        "@api.constrains(\"waran_pl_v2_bucket\", \"account_type\")" in model_source,
        "account type constraint must watch mapping and account_type",
    )
    require("raise ValidationError" in model_source, "constraint must raise ValidationError")

    manifest = ast.literal_eval(
        (MODULE_DIR / "__manifest__.py").read_text(encoding="utf-8")
    )
    require(
        "mis_template_financial_report" in manifest["depends"],
        "must depend on mis_template_financial_report",
    )
    require(manifest.get("license") == "AGPL-3", "manifest license must be AGPL-3")
    require(
        set(manifest["data"])
        == {"data/mis_report.xml", "views/account_account_views.xml"},
        "unexpected data files in manifest",
    )

    views_source = (MODULE_DIR / "views" / "account_account_views.xml").read_text(
        encoding="utf-8"
    )
    for needle in (
        'ref="account.view_account_form"',
        'name="waran_pl_v2_bucket"',
        'groups="account.group_account_user,account.group_account_manager"',
    ):
        require(needle in views_source, f"view missing {needle}")
    ET.fromstring(views_source)

    require(
        not (MODULE_DIR / "security" / "ir.model.access.csv").exists(),
        "must reuse base account.account ACLs, no new ACL needed",
    )


def check_upstream_untouched():
    data_dir = REPO_ROOT / "mis_template_financial_report" / "data"
    kpi_path = data_dir / "mis_report_kpi.xml"
    report_path = data_dir / "mis_report.xml"
    require(kpi_path.exists(), "upstream mis_template_financial_report missing")
    upstream = kpi_path.read_text(encoding="utf-8")
    for needle in (
        'id="kpi_profit"',
        'id="kpi_loss"',
        "profit - loss",
        "-balp[('account_type', 'like', 'income%')][]",
        "balp[('account_type', 'like', 'expense%')][]",
    ):
        require(needle in upstream, f"upstream KPI data changed/missing {needle}")
    require(report_path.exists(), "upstream mis_report.xml missing")
    upstream_reports = report_path.read_text(encoding="utf-8")
    for needle in ('id="report_pl"', 'id="report_bs"'):
        require(
            needle in upstream_reports,
            f"upstream report data changed/missing {needle}",
        )
    if (REPO_ROOT / ".git").exists():
        proc = subprocess.run(
            [
                "git",
                "status",
                "--porcelain",
                "--",
                "mis_template_financial_report",
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            require(
                proc.stdout.strip() == "",
                f"upstream module modified:\n{proc.stdout}",
            )


def main():
    kpis = _load_kpis()
    check_fixture(kpis)
    check_python_and_views()
    check_upstream_untouched()
    values = evaluate(
        kpis,
        [
            account("400000", "income", credit=115000),
            account("490000", "income_other", credit=500),
            account("500000", "expense_direct_cost", debit=60000),
            account("600000", "expense", debit=18000),
            account("680000", "expense_depreciation", debit=6000),
            account("670000", "expense", debit=1500, bucket="interest_expense"),
            account("690000", "expense", debit=6000, bucket="income_tax"),
            account("100000", "asset_cash", debit=24000),
        ],
    )
    print("offline checks OK")
    for name in (
        "revenue",
        "cogs",
        "gross_profit",
        "opex",
        "other_op_income",
        "ebit",
        "interest_expense",
        "profit_before_tax",
        "income_tax",
        "net_profit",
    ):
        print(f"  {name}: {values[name]:.2f}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OfflineFailure as exc:
        print(f"OFFLINE CHECK FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
