"""One made-up month through the scripts in the order the skills run them, with the shipped packs.

It proves the scripts fit together: one script's result is the next one's input. Every company,
person and number here is made up.
"""

import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for part in ("payroll", "ledger", "tax", "close", "reporting", "payables", "receivables"):
    sys.path.insert(0, str(ROOT / "engine" / part))
import close  # noqa: E402
import invoicing  # noqa: E402
import journals  # noqa: E402
import payment_list  # noqa: E402
import payroll  # noqa: E402
import reporting  # noqa: E402
import schedules  # noqa: E402
import tds  # noqa: E402


def pack(name):
    return json.loads((ROOT / "engine" / "packs" / "in" / f"in_{name}.json").read_text())


class Month(unittest.TestCase):
    def test_payroll_to_journal_to_deposit(self):
        rules = pack("payroll")
        policy = {"tax": {"method": "remaining_months"}, "leave": {"day_rate": {"basis": "fixed", "days": 30}},
                  "statutory": [{k: v for k, v in rules["statutory"]["provident_fund"].items() if k != "comment"}],
                  "professional_tax": {k: v for k, v in rules["professional_tax"]["KA"].items() if k in ("min_earned", "amount", "month_amounts")},
                  "accounts": {"salary_payable": "Salary Payable - {name}"}}
        people = [{"id": "E01", "name": "Asha Rao", "monthly_gross": 150000, "components": [{"name": "Basic", "percent_of_gross": 50}, {"name": "Other", "remainder": True}]},
                  {"id": "E02", "name": "Ben Lim", "monthly_gross": 60000, "components": [{"name": "Basic", "percent_of_gross": 50}, {"name": "Other", "remainder": True}]}]
        history = {}
        for month in ("2026-04", "2026-05"):
            out = payroll.run({"month": month, "tax_table": pack("income_tax")["regimes"]["new-2026-27"], "policy": policy, "employees": people,
                               "inputs": {"E01": {"unpaid_leave_days": 0}, "E02": {"unpaid_leave_days": 2}}, "history": history})
            history[month] = out["month_entry"]
        self.assertEqual(out["ytd"]["E01"]["months"], 2)
        self.assertEqual(out["rows"][1]["tax"], 0)                              # under the rebate limit
        self.assertEqual(out["rows"][1]["professional_tax"], 200)

        accounts = [x["account"] for x in out["journal"]["lines"]]
        checked = journals.check({"journals": [out["journal"]], "accounts": accounts, "period": "2026-05", "lock_date": "2026-04-30"})
        self.assertTrue(checked["ok"], checked)
        self.assertIn("Salary Payable - Asha Rao", accounts)

        table = pack("tds")
        bills = tds.bills({"table": table, "bills": [{"id": "b1", "vendor": "Kite Design", "date": "2026-05-10", "kind": "professional", "amount": 118000, "tax_in_amount": 18000}],
                           "vendors": {"Kite Design": {"payee_type": "other", "has_tax_id": True, "resident": True}}})
        deposit = tds.deposit({"table": table, "month": "2026-05", "lines": bills["by_code"], "salary": {"code": table["salary"]["code"], "tax": out["totals"]["tax"]},
                               "books_payable": float(Decimal(str(bills["total_tax"])) + Decimal(str(out["totals"]["tax"])))})
        self.assertTrue(deposit["agrees_with_books"])
        self.assertEqual(deposit["due_date"], "2026-06-07")

        cal = close.calendar({"pack": pack("calendar"), "registrations": ["tds", "professional_tax"], "from": "2026-06-01", "to": "2026-06-30", "as_of": "2026-06-01"})
        self.assertEqual([(r["key"], r["due"]) for r in cal["rows"]], [("tds_deposit", "2026-06-07"), ("professional_tax", "2026-06-20")])

        plan = payment_list.plan({"as_of": "2026-06-01", "currency": "INR", "bills": [{"id": "b1", "vendor": "Kite Design", "bill_number": "K-9", "bill_date": "2026-05-10",
                                                                    "balance": 118000, "tax_to_withhold": bills["rows"][0]["tax"]}]})
        self.assertEqual(plan["rows"][0]["pay"], 108000)

    def test_invoice_to_receipt_to_statements(self):
        built = invoicing.build({"date": "2026-05-31", "terms_days": 15, "currency": "USD", "lines": [{"description": "Work", "quantity": 100, "rate": 50}],
                                 "numbering": {"pattern": "{prefix}-{fy2}-{seq:03d}", "prefix": "S", "year_start_month": 4}})
        self.assertEqual((built["number"], built["total"], built["due_date"]), ("S-26-001", 5000, "2026-06-15"))
        open_invoices = [{"id": "i1", "customer": "Arc Ltd", "number": built["number"], "due_date": built["due_date"], "balance": built["total"], "currency": "USD"}]
        aging = invoicing.aging({"as_of": "2026-06-20", "invoices": open_invoices, "reminder_stages": [{"name": "gentle", "from_days_overdue": 3}]})
        self.assertEqual(aging["reminders"], ["i1"])
        got = invoicing.receipts({"invoices": open_invoices, "max_bank_charge": 30, "receipts": [{"id": "r1", "amount": 4980, "settled_amount": 418320, "narration": "ARC LTD S-26-001"}]})
        self.assertEqual((got["rows"][0]["how"], got["rows"][0]["rate"]), ("less bank charge", 84.0))

        adjust = schedules.run({"month": "2026-05", "fixed_assets": [{"id": "a", "description": "Laptop", "cost": 72000, "in_use_from": "2026-04-01", "life_months": 36}],
                                "accruals": [{"id": "x", "description": "Audit fee", "amount": 5000, "expense_account": "Audit Fees"}]})
        self.assertTrue(journals.check({"journals": adjust["journals"] + adjust["reversals"]})["ok"])

        # Books after the entries above (debit-positive), built so both dates balance.
        accounts = [
            {"name": "Sales", "type": "income", "opening": -400000, "closing": -820000},
            {"name": "Salaries", "type": "expense", "opening": 210000, "closing": 420000},
            {"name": "Audit Fees", "type": "expense", "opening": 0, "closing": 5000},
            {"name": "Depreciation Expense", "type": "expense", "opening": 2000, "closing": 4000, "non_cash": True},
            {"name": "Bank", "type": "bank", "opening": 500000, "closing": 290000},
            {"name": "Customers", "type": "accounts_receivable", "opening": 0, "closing": 420000},
            {"name": "Laptop", "type": "fixed_asset", "opening": 72000, "closing": 72000},
            {"name": "Accumulated Depreciation", "type": "fixed_asset", "opening": -2000, "closing": -4000},
            {"name": "Accrued Expenses", "type": "other_current_liability", "opening": 0, "closing": -5000},
            {"name": "Capital", "type": "equity", "opening": -382000, "closing": -382000},
        ]
        self.assertEqual(sum(a["opening"] for a in accounts), 0)
        self.assertEqual(sum(a["closing"] for a in accounts), 0)
        out = reporting.statements({"period": {"from": "2026-05-01", "to": "2026-05-31"}, "accounts": accounts})
        self.assertEqual(out["problems"], [])
        self.assertEqual(out["profit_and_loss"]["net_profit"]["period"], 203000)
        self.assertEqual((out["cash_flow"]["operating"], out["cash_flow"]["net_change"]), (-210000, -210000))

        rows = [{"account": r["name"], "type": s["class"], "current": r["period"], "prior": r["year_to_date"] - r["period"]}
                for s in out["profit_and_loss"]["sections"] for r in s["rows"]]
        flux = reporting.flux({"thresholds": {"amount": 1000, "percent": 10}, "rows": rows})
        self.assertEqual(flux["to_explain"], ["Audit Fees"])

    def test_close_tracker_reads_what_the_modes_record(self):
        template = json.loads((ROOT / "engine" / "close" / "close_checklist.json").read_text())
        # A task done once for each bank account is recorded as <task>.<account>, as the bank modes do.
        done = {t["key"] + (".main-1111" if t.get("per") else ""): {"status": "done", "note": "", "updated_at": "2026-06-05T00:00:00Z"}
                for t in template["tasks"] if t["key"] != template["lock_task"]}
        out = close.checklist({"template": template, "close": {"schema": 1, "month": "2026-05", "tasks": done},
                               "registrations": ["tds", "gst_monthly", "payroll", "sales", "claims"], "parts": {"bank_accounts": ["main-1111"]}})
        self.assertTrue(out["ready_to_lock"])
        self.assertEqual(out["next"], [])
        self.assertTrue({t["key"]: t for t in out["tasks"]}[template["lock_task"]]["can_start"])


if __name__ == "__main__":
    unittest.main()
