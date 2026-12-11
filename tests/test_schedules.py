"""Tests for engine/close/schedules.py. Every asset, account and number here is made up."""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "close"))
sys.path.insert(0, str(ROOT / "engine" / "ledger"))
import journals  # noqa: E402
import schedules  # noqa: E402


def run(month="2026-11", **lists):
    return schedules.run({"month": month, **lists})


def journal(out, ref):
    return next(j for j in out["journals"] + out["reversals"] if j["reference"] == ref)


def sides(j):
    return [(x["account"], x["debit"], x["credit"]) for x in j["lines"]]


class Spread(unittest.TestCase):
    def test_by_months_and_by_days(self):
        out = run(prepaids=[{"id": "ins", "description": "Insurance", "amount": 120000, "start": "2026-10-01", "end": "2027-09-30", "method": "months", "expense_account": "Insurance"},
                            {"id": "tool", "amount": 36500, "start": "2026-11-16", "end": "2027-11-15"}])
        rows = {r["id"]: r for r in out["schedules"]["prepaids"]}
        self.assertEqual((rows["ins"]["month_charge"], rows["ins"]["recognised_to_date"], rows["ins"]["remaining"]), (10000, 20000, 100000))
        self.assertEqual(rows["tool"]["month_charge"], 1500)                       # 15 of 365 days
        self.assertEqual(sides(journal(out, "PREPAID-2026-11")), [("Insurance", 10000, 0), ("Prepaid Expense Charge", 1500, 0), ("Prepaid Expenses", 0, 11500)])

    def test_a_schedule_ends_on_its_exact_amount(self):
        item = {"id": "p", "amount": 1000, "start": "2026-10-10", "end": "2026-12-20", "method": "months"}
        charges = [run(m, prepaids=[item])["schedules"]["prepaids"][0]["month_charge"] for m in ("2026-09", "2026-10", "2026-11", "2026-12", "2027-01")]
        self.assertEqual(charges, [0, 333.33, 333.34, 333.33, 0])
        last = run("2026-12", prepaids=[item])
        self.assertEqual(last["schedules"]["prepaids"][0]["remaining"], 0)
        self.assertIn("ends this month: p", last["warnings"][0])

    def test_deferred_revenue_moves_to_revenue(self):
        out = run(deferred_revenue=[{"id": "d", "description": "Annual plan", "amount": 12000, "start": "2026-11-01", "end": "2027-10-31", "method": "months", "revenue_account": "Plan Sales"}])
        self.assertEqual(sides(journal(out, "DEFREV-2026-11")), [("Deferred Revenue", 1000, 0), ("Plan Sales", 0, 1000)])


class Depreciation(unittest.TestCase):
    def test_straight_line_with_a_part_first_month(self):
        asset = {"id": "lap", "description": "Laptop", "cost": 90000, "in_use_from": "2026-05-16", "life_months": 36}
        r = run(fixed_assets=[asset])["schedules"]["fixed_assets"][0]
        self.assertEqual((r["month_charge"], r["accumulated"], r["book_value"]), (2500, 16290.32, 73709.68))    # May: 16 of 31 days
        self.assertEqual(run("2026-05", fixed_assets=[asset])["schedules"]["fixed_assets"][0]["month_charge"], 1290.32)
        full = run(fixed_assets=[{**asset, "first_month": "full"}])["schedules"]["fixed_assets"][0]
        self.assertEqual(full["accumulated"], 17500)

    def test_stops_at_cost_less_salvage(self):
        asset = {"id": "ph", "cost": 1300, "salvage": 100, "in_use_from": "2025-01-01", "life_months": 12}
        r = run(fixed_assets=[asset])
        self.assertEqual((r["schedules"]["fixed_assets"][0]["month_charge"], r["schedules"]["fixed_assets"][0]["accumulated"]), (0, 1200))
        self.assertTrue(r["schedules"]["fixed_assets"][0]["fully_depreciated"])
        self.assertEqual(r["journals"], [])

    def test_written_down_value_by_financial_year(self):
        asset = {"id": "srv", "cost": 100000, "in_use_from": "2025-04-01", "method": "written_down", "rate_percent": 40}
        r = schedules.run({"month": "2026-11", "year_start_month": 4, "fixed_assets": [asset]})["schedules"]["fixed_assets"][0]
        self.assertEqual((r["month_charge"], r["accumulated"]), (2000, 56000))      # year 1: 40,000. Year 2: 24,000 a year, 8 months gone

    def test_disposal_stops_the_charge(self):
        asset = {"id": "van", "cost": 36000, "in_use_from": "2026-01-01", "life_months": 36, "disposed_on": "2026-11-15"}
        self.assertEqual(run(fixed_assets=[asset])["schedules"]["fixed_assets"][0]["month_charge"], 500)
        self.assertEqual(run("2026-12", fixed_assets=[asset])["schedules"]["fixed_assets"][0]["month_charge"], 0)

    def test_books_and_schedule_disagree_is_a_warning(self):
        asset = {"id": "lap", "cost": 90000, "in_use_from": "2026-05-16", "life_months": 36, "accumulated_in_books": 10000}
        self.assertIn("the books show 10000", run(fixed_assets=[asset])["warnings"][0])

    def test_one_journal_with_merged_lines(self):
        out = run(fixed_assets=[{"id": "a", "description": "Desk", "cost": 12000, "in_use_from": "2026-01-01", "life_months": 12, "accumulated_account": "Furniture"},
                                {"id": "b", "description": "Chair", "cost": 6000, "in_use_from": "2026-01-01", "life_months": 12, "accumulated_account": "Furniture"},
                                {"id": "c", "description": "Laptop", "cost": 24000, "in_use_from": "2026-01-01", "life_months": 24, "accumulated_account": "Computers"}])
        self.assertEqual(sides(journal(out, "DEPR-2026-11")), [("Depreciation Expense", 2500, 0), ("Computers", 0, 1000), ("Furniture", 0, 1500)])
        self.assertEqual(out["totals"]["depreciation"], 2500)

    def test_bad_asset(self):
        for bad in ({"id": "x", "cost": 1, "in_use_from": "2026-01-01"}, {"id": "x", "cost": 1, "in_use_from": "2026-01-01", "method": "written_down"},
                    {"id": "x", "cost": 1, "in_use_from": "2026-01-01", "method": "magic"}):
            with self.assertRaises(schedules.BadInput):
                run(fixed_assets=[bad])


class AccrualsAndCurrency(unittest.TestCase):
    def test_accruals_and_unbilled_revenue_reverse_on_the_first_day_of_next_month(self):
        out = run(accruals=[{"id": "audit", "description": "Audit fee", "amount": 10000, "expense_account": "Audit Fees"}, {"id": "bonus", "amount": 5000, "reverse": False}],
                  unbilled_revenue=[{"id": "u", "description": "Hours not invoiced", "amount": 3000.5, "revenue_account": "Service Sales"}])
        self.assertEqual(sides(journal(out, "ACCR-2026-11")), [("Audit Fees", 10000, 0), ("Accrued Expenses", 0, 10000)])
        rev = journal(out, "ACCR-2026-11-REV")
        self.assertEqual((rev["date"], sides(rev)), ("2026-12-01", [("Audit Fees", 0, 10000), ("Accrued Expenses", 10000, 0)]))
        self.assertEqual(sides(journal(out, "UNBILLED-2026-11")), [("Unbilled Revenue", 3000.5, 0), ("Service Sales", 0, 3000.5)])
        self.assertEqual([j["reference"] for j in out["reversals"]], ["ACCR-2026-11-REV", "UNBILLED-2026-11-REV"])
        self.assertEqual(journal(out, "ACCR-2026-11-KEEP")["total"], 5000)

    def test_currency_gain_and_loss(self):
        out = run(fx={"rates": {"USD": 84.25}, "gain_loss_account": "FX Difference", "balances": [
            {"id": "r", "account": "Receivables USD", "currency": "USD", "kind": "asset", "foreign_balance": 1000, "book_balance": 83100},
            {"id": "p", "account": "Payables USD", "currency": "USD", "kind": "liability", "foreign_balance": 200, "book_balance": 16500}]})
        rows = {r["id"]: r for r in out["schedules"]["fx"]}
        self.assertEqual((rows["r"]["revalued"], rows["r"]["gain"]), (84250, 1150))
        self.assertEqual((rows["p"]["revalued"], rows["p"]["gain"]), (16850, -350))
        self.assertEqual(out["totals"]["fx_gain"], 800)
        self.assertEqual(sorted(sides(journal(out, "FXREVAL-2026-11"))),
                         [("FX Difference", 0, 1150), ("FX Difference", 350, 0), ("Payables USD", 0, 350), ("Receivables USD", 1150, 0)])
        self.assertEqual(out["reversals"], [])
        with self.assertRaises(schedules.BadInput):
            run(fx={"rates": {}, "balances": [{"id": "r", "account": "A", "currency": "EUR", "kind": "asset", "foreign_balance": 1, "book_balance": 1}]})

    def test_every_journal_passes_the_journal_check(self):
        out = run(prepaids=[{"id": "p", "amount": 999.99, "start": "2026-11-03", "end": "2027-02-17"}],
                  fixed_assets=[{"id": "a", "cost": 81234.56, "in_use_from": "2026-03-09", "life_months": 37}],
                  accruals=[{"id": "x", "amount": 123.45}], unbilled_revenue=[{"id": "u", "amount": 0.01}])
        check = journals.check({"journals": out["journals"] + out["reversals"]})
        self.assertTrue(check["ok"], check)
        self.assertEqual(Decimal(str(check["total"])), sum(Decimal(str(j["total"])) for j in out["journals"] + out["reversals"]))

    def test_nothing_to_do_gives_no_journals(self):
        self.assertEqual(run()["journals"], [])


if __name__ == "__main__":
    unittest.main()
