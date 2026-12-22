===============================================
Waran Profit & Loss V2 MIS template
===============================================

This addon adds a distinct **Profit & Loss (V2)** MIS report template. It
depends on ``account``, ``mis_builder``, and ``mis_template_financial_report``.
It does not modify the existing Profit & Loss or Balance Sheet templates from
``mis_template_financial_report``.

Configuration
=============

Account mapping
---------------

Every account has an optional **P&L V2 bucket** field on the account form
(Accounting tab). It is visible to the accountant groups
(``account.group_account_user`` and ``account.group_account_manager``) and uses
the existing ``account.account`` ACLs; this module adds no ACL bypass. Selected
buckets are stored on ``account.account`` as ``waran_pl_v2_bucket``:

* Revenue
* Cost of goods sold
* Operating expenses (including depreciation)
* Other operating income
* Other operating expenses
* Interest income
* Interest expense
* Other non-operating gains/(losses)
* Income tax

For an **unmapped** P&L account, the account type provides the initial default:

* ``income`` -> Revenue
* ``expense_direct_cost`` -> Cost of goods sold
* ``expense``, ``expense_depreciation``, ``expense_other`` -> Operating
  expenses (including depreciation)
* ``income_other`` -> Other operating income

There is no default for Other operating expenses, Interest income, Interest
expense, Other non-operating gains/(losses), or Income tax. In particular,
**explicitly map income tax and interest accounts** on the account form.
Unmapped tax/interest accounts with type ``expense`` stay in Operating
expenses, and unmapped interest income with type ``income`` stays in Revenue.
This module never guesses tax or interest accounts by code or name.

Explicit mapping is exclusive: an account with a bucket set is removed from
every account-type default expression, so it is counted in exactly one bucket.
Explicit buckets accept any profit and loss account and override the account
type default (for example, an ``expense`` account explicitly mapped to Cost of
goods sold).

Balance sheet account types (all ``asset_*``, ``liability_*``, ``equity``,
``equity_unaffected``, ``off_balance``) cannot be mapped. A constraint raises a
validation error on creation/update, and also prevents changing the account
type of an already mapped account to a balance sheet type; clear or remap the
bucket before changing the account type.

Sign conventions
----------------

The report uses MIS ``balp`` (period balance = debit - credit):

* Revenue, Other operating income, Interest income, and Other non-operating
  gains/(losses) are shown positive for credit balances. Other non-operating
  gains/(losses) is signed: a credit balance is a positive gain, a debit
  balance is a negative loss.
* Cost of goods sold, Operating expenses, Other operating expenses, Interest
  expense, and Income tax are shown positive for debit balances.

Report layout
-------------

The template computes Revenue, Cost of goods sold, Gross profit, Operating
expenses (OpEx), Other operating income, Other operating expenses, Operating
profit (EBIT), Interest income, Interest expense, Other non-operating
gains/(losses), Profit before tax, Income tax, and Net profit / loss.

No company-specific MIS instance is seeded. Create one manually:

1. Go to MIS Reports and create a new MIS Report Instance.
2. Select the report **Profit & Loss (V2)**.
3. Add a period with fixed dates (From/To), or set an appropriate period
   configuration, so the report has a date range.
4. Check the Target Moves setting on the instance. The MIS Builder default is
   **All Posted Entries** (posted entries only); choose **All Entries** only if
   draft entries should be included. The report follows the selected scope.

Data update handling
====================

The new report, KPI, and style references in ``data/mis_report.xml`` are
loaded with ``noupdate="1"``. Upgrade of the module will therefore not
overwrite or update them, and local edits made in the MIS Builder UI persist
across upgrades. The 19.0.1.0.1 upgrade ships
``migrations/19.0.1.0.1/post-migrate.py`` to update the report title,
description, and three KPI labels on existing installations; later template
changes need the same treatment. To adopt a later template change manually,
update the affected KPI records (or remove/recreate the report records and
upgrade, after checking existing MIS report instances that reference the
report).

Tests and offline checks
========================

Odoo tests are in ``tests/test_waran_mis_pl_v2.py`` and cover fixture
calculations, loss, mapping exclusivity, sign handling, invalid balance sheet
mappings, posted-entry scope, and unchanged upstream templates. Run them with
the standard Odoo test command for this module, for example::

  odoo-bin -d <database> -i waran_mis_pl_v2 --test-tags /waran_mis_pl_v2

The stdlib-only offline checker validates XML expressions and fixture
arithmetic without an Odoo runtime::

  python3 waran_mis_pl_v2/tools/offline_check.py

License and attribution
=======================

AGPL-3.0 or later. The report structure and MIS template approach are derived
from ``mis_template_financial_report`` (Copyright 2020 Hunki Enterprises BV,
Odoo Community Association) and retain its AGPL attribution.
