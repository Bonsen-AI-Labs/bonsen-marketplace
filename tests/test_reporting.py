"""Tests for engine/reporting/reporting.py. Every account, party and number here is made up."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "reporting"))
import reporting as rp  # noqa: E402


def cli(module, command, data, *more):
    """Run a script the way a skill does: a JSON file in, the printed JSON back."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.json"
        src.write_text(json.dumps(data))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = module.main([command, "--in", str(src), *[str(m) for m in more]])
    return code, json.loads(out.getvalue())


def acct(name, kind, opening, closing, **more):
    return {"name": name, "type": kind, "opening": opening, "closing": closing, **more}


# Debit-positive balances at the end of October and of November. Both sets add up to 0.
ACCOUNTS = [
    acct("Sales", "Income", -500000, -600000),
    acct("Delivery cost", "Cost Of Goods Sold", 200000, 240000),
    acct("Salaries", "Expense", 150000, 180000),
    acct("Depreciation", "Expense", 14000, 16000, non_cash=True),
    acct("Interest earned", "Other Income", -1000, -1500),
    acct("Bank", "Bank", 300000, 295500),
    acct("Customers", "Accounts Receivable", 80000, 100000),
    acct("Equipment", "Fixed Asset", 100000, 110000),
    acct("Equipment depreciation", "Fixed Asset", -14000, -16000),
    acct("Suppliers", "Accounts Payable", -50000, -55000),
    acct("Loan", "Long Term Liability", -100000, -90000),
    acct("Capital", "Equity", -179000, -179000),
]
PERIOD = {"from": "2026-11-01", "to": "2026-11-30"}


class Statements(unittest.TestCase):
    def setUp(self):
        # Equipment was bought and the loan repaid: a person read those entries and all went through the bank.
        self.out = rp.statements({"period": PERIOD, "accounts": ACCOUNTS, "non_cash_reviewed": True})

    def test_profit_and_loss(self):
        pl = self.out["profit_and_loss"]
        self.assertEqual([pl[k]["period"] for k in ("revenue", "gross_profit", "operating_profit", "profit_before_tax", "net_profit")], [100000, 60000, 28000, 28500, 28500])
        self.assertEqual(pl["net_profit"]["year_to_date"], 165500)
        self.assertEqual(pl["margins"], {"gross_percent": 60.0, "operating_percent": 28.0, "net_percent": 28.5})
        self.assertEqual([s["class"] for s in pl["sections"]], ["income", "cost_of_sales", "expense", "other_income"])
        self.assertEqual([r["name"] for r in pl["sections"][2]["rows"]], ["Salaries", "Depreciation"])

    def test_balance_sheet(self):
        bs = self.out["balance_sheet"]
        self.assertEqual((bs["total_assets"], bs["total_liabilities"], bs["total_equity"]), (489500, 145000, 344500))
        self.assertEqual((bs["profit_this_year"], bs["balanced"], bs["difference"]), (165500, True, 0))
        self.assertEqual(bs["as_at"], "2026-11-30")

    def test_cash_flow_agrees_with_the_bank(self):
        cf = self.out["cash_flow"]
        self.assertEqual((cf["operating"], cf["investing"], cf["financing"], cf["net_change"]), (15500, -10000, -10000, -4500))
        self.assertEqual(cf["working_capital"], {"receivables": -20000, "other_current_assets": 0, "payables": 5000, "other_current_liabilities": 0})
        self.assertEqual((cf["cash_opening"], cf["cash_closing"], cf["agrees_with_cash_accounts"]), (300000, 295500, True))
        self.assertEqual(self.out["problems"], [])

    def test_ratios(self):
        r = self.out["ratios"]
        self.assertEqual((r["current_ratio"], r["days_sales_outstanding"], r["days_payables_outstanding"]), (7.19, 30.0, 22.9))
        self.assertEqual((r["working_capital"], r["cash_burn"], r["runway_periods"]), (340500, 0, None))

    def test_a_trial_balance_that_does_not_balance_is_reported(self):
        accounts = [dict(a) for a in ACCOUNTS]
        accounts[5]["closing"] = 290000
        out = rp.statements({"period": PERIOD, "accounts": accounts, "non_cash_reviewed": True})
        self.assertFalse(out["balance_sheet"]["balanced"])
        self.assertEqual(len(out["problems"]), 2)

    def test_a_purchase_with_no_cash_is_not_shown_as_cash(self):
        # One pair of trial balances, two stories: equipment of 100 and a loan of 100, the bank unchanged.
        accounts = [acct("Bank", "cash", 500, 500), acct("Equipment", "fixed_asset", 0, 100),
                    acct("Loan", "long_term_liability", 0, -100), acct("Capital", "equity", -500, -500)]
        data = {"period": PERIOD, "accounts": accounts}
        # With no evidence the section totals are not presented as verified.
        code, out = cli(rp, "statements", data)
        cf = out["cash_flow"]
        self.assertEqual((code, cf["agrees_with_cash_accounts"], cf["sections_verified"]), (0, True, False))
        self.assertEqual(len(out["problems"]), 1)
        self.assertIn("not verified", out["problems"][0])
        # Story 1: the lender paid the supplier directly. No cash moved in either section.
        item = {"description": "Machine paid for by the lender", "amount": 100, "asset": "fixed_asset", "funded_by": "long_term_liability"}
        _, out = cli(rp, "statements", {**data, "non_cash_items": [item], "non_cash_reviewed": True})
        cf = out["cash_flow"]
        self.assertEqual((cf["investing"], cf["financing"], cf["net_change"], cf["sections_verified"]), (0, 0, 0, True))
        self.assertEqual((cf["non_cash_items"], cf["agrees_with_cash_accounts"], out["problems"]), ([item], True, []))
        # Story 2: the loan reached the bank, then the bank paid for the machine. Both are cash.
        _, out = cli(rp, "statements", {**data, "non_cash_reviewed": True})
        cf = out["cash_flow"]
        self.assertEqual((cf["investing"], cf["financing"], cf["net_change"], cf["sections_verified"], out["problems"]), (-100, 100, 0, True, []))
        # Bought on supplier credit: taken out of investing and out of the change in payables.
        on_credit = [acct("Bank", "cash", 500, 500), acct("Equipment", "fixed_asset", 0, 100), acct("Suppliers", "payable", 0, -100), acct("Capital", "equity", -500, -500)]
        _, out = cli(rp, "statements", {"period": PERIOD, "accounts": on_credit,
                                        "non_cash_items": [{**item, "funded_by": "payable"}]})
        cf = out["cash_flow"]
        self.assertEqual((cf["operating"], cf["investing"], cf["working_capital"]["payables"], out["problems"]), (0, 0, 0, []))
        # A month with only depreciation needs no evidence.
        quiet = [acct("Bank", "cash", 500, 500), acct("Equipment", "fixed_asset", 100, 90), acct("Depreciation", "expense", 0, 10, non_cash=True), acct("Capital", "equity", -600, -600)]
        _, out = cli(rp, "statements", {"period": PERIOD, "accounts": quiet})
        self.assertEqual((out["cash_flow"]["sections_verified"], out["problems"]), (True, []))

    def test_burn_and_runway(self):
        out = rp.statements({"period": PERIOD, "accounts": [acct("Salaries", "expense", 0, 50000), acct("Bank", "cash", 200000, 150000), acct("Capital", "equity", -200000, -200000)]})
        self.assertEqual((out["ratios"]["cash_burn"], out["ratios"]["runway_periods"]), (50000, 3.0))
        self.assertIsNone(out["profit_and_loss"]["margins"]["net_percent"])

    def test_unknown_type_needs_a_type_map(self):
        accounts = ACCOUNTS + [acct("Deposits", "Security Deposit", 0, 0)]
        with self.assertRaises(rp.BadInput):
            rp.statements({"period": PERIOD, "accounts": accounts})
        out = rp.statements({"period": PERIOD, "accounts": accounts, "type_map": {"Security Deposit": "other_asset"}})
        self.assertTrue(out["balance_sheet"]["balanced"])


class Flux(unittest.TestCase):
    def setUp(self):
        self.out = rp.flux({"thresholds": {"amount": 2000, "percent": 10}, "rows": [
            {"account": "Sales", "type": "income", "current": 120000, "prior": 100000, "budget": 110000},
            {"account": "Software", "type": "expense", "current": 42000, "prior": 30000, "budget": 35000},
            {"account": "Rent", "type": "expense", "current": 50000, "prior": 50000},
            {"account": "Travel", "type": "expense", "current": 3000, "prior": 0},
            {"account": "Legal", "type": "expense", "current": 0, "prior": 8000},
            {"account": "Snacks", "type": "expense", "current": 1200, "prior": 1000}],
            "detail": {"Software": {"current": [{"party": "Vendor A", "amount": 30000}, {"party": "Vendor B", "amount": 12000}], "prior": [{"party": "Vendor A", "amount": 30000}]}}})
        self.by = {r["account"]: r for r in self.out["rows"]}

    def test_what_to_explain(self):
        self.assertEqual(self.out["to_explain"], ["Sales", "Software", "Legal", "Travel"])
        self.assertEqual(self.by["Travel"]["why_flagged"], ["new this period"])
        self.assertEqual(self.by["Legal"]["why_flagged"], ["stopped this period"])
        self.assertEqual(self.by["Software"]["why_flagged"], ["change above the thresholds", "away from the budget by more than the thresholds"])
        self.assertEqual(self.by["Sales"]["why_flagged"], ["change above the thresholds"])          # 9.1% over budget is inside the threshold

    def test_good_or_bad_depends_on_the_kind_of_account(self):
        self.assertEqual([self.by[k]["good"] for k in ("Sales", "Software", "Legal", "Rent")], [True, False, True, None])
        self.assertEqual((self.by["Software"]["change_percent"], self.by["Travel"]["change_percent"]), (40.0, None))
        self.assertEqual((self.by["Software"]["budget_variance"], self.by["Software"]["budget_good"]), (7000, False))

    def test_drivers_and_totals(self):
        self.assertEqual(self.by["Software"]["drivers"], [{"party": "Vendor B", "current": 12000, "prior": 0, "change": 12000, "what": "new"}])
        self.assertEqual(self.out["totals"]["current"], {"income": 120000, "cost": 96200, "profit": 23800})
        self.assertEqual(self.out["totals"]["prior"]["profit"], 11000)
        self.assertIn("budget", self.out["totals"])


class Forecast(unittest.TestCase):
    def test_methods_and_known_changes(self):
        out = rp.forecast({
            "history": [{"month": "2026-09", "lines": {"Sales": 100000, "Salaries": 50000, "Rent": 10000, "Hosting": 4000}},
                        {"month": "2026-11", "lines": {"Sales": 120000, "Salaries": 50000, "Rent": 12000, "Hosting": 4800}},
                        {"month": "2026-10", "lines": {"Sales": 110000, "Salaries": 50000, "Rent": 10000, "Hosting": 4400}}],
            "types": {"Sales": "income"}, "months": 3,
            "lines": {"Sales": {"method": "growth", "percent": 10}, "Hosting": {"method": "percent_of", "of": "Sales", "percent": 4},
                      "Rent": {"method": "last"}, "Insurance": {"method": "fixed", "amount": 1000}},
            "known": [{"month": "2027-01", "line": "Salaries", "amount": 20000, "note": "new joiner"}, {"month": "2027-02", "line": "Bonus", "amount": 30000, "mode": "set"}]})
        self.assertEqual([m["month"] for m in out["months"]], ["2026-12", "2027-01", "2027-02"])
        self.assertEqual([m["income"] for m in out["months"]], [132000, 145200, 159720])
        self.assertEqual([m["lines"]["Hosting"] for m in out["months"]], [5280, 5808, 6388.8])
        self.assertEqual([m["lines"]["Salaries"] for m in out["months"]], [50000, 70000, 70000])
        self.assertEqual([m["lines"]["Bonus"] for m in out["months"]], [0, 0, 30000])
        self.assertEqual([m["profit"] for m in out["months"]], [63720, 56392, 40331.2])
        self.assertEqual(out["assumptions"]["Salaries"], "average of the last 3 months")
        self.assertEqual(out["totals"]["profit"], 160443.2)
        self.assertIn("new joiner", out["known_changes"][0])

    def test_a_percentage_line_follows_the_known_changes_of_its_source(self):
        base = {"history": [{"month": "2026-11", "lines": {"Sales": 100000, "Hosting": 4000}}], "types": {"Sales": "income"}, "months": 3,
                "lines": {"Sales": {"method": "last"}, "Hosting": {"method": "percent_of", "of": "Sales", "percent": 4}}}
        # A lasting increase of sales from the first month.
        _, out = cli(rp, "forecast", {**base, "known": [{"month": "2026-12", "line": "Sales", "amount": 100000}]})
        self.assertEqual([(m["income"], m["lines"]["Hosting"], m["profit"]) for m in out["months"]], [(200000, 8000, 192000)] * 3)
        # A one-month override of sales changes hosting in that month only.
        _, out = cli(rp, "forecast", {**base, "known": [{"month": "2027-01", "line": "Sales", "amount": 150000, "mode": "set"}]})
        self.assertEqual([(m["income"], m["lines"]["Hosting"], m["profit"]) for m in out["months"]],
                         [(100000, 4000, 96000), (150000, 6000, 144000), (100000, 4000, 96000)])
        # A known change of the percentage line itself is applied after it is worked out.
        _, out = cli(rp, "forecast", {**base, "known": [{"month": "2026-12", "line": "Sales", "amount": 100000}, {"month": "2027-02", "line": "Hosting", "amount": 500}]})
        self.assertEqual([m["lines"]["Hosting"] for m in out["months"]], [8000, 8000, 8500])

    def test_bad_input(self):
        history = [{"month": "2026-11", "lines": {"Sales": 1}}]
        for bad in ({"history": []}, {"history": history, "lines": {"Sales": {"method": "magic"}}}, {"history": history, "lines": {"X": {"method": "percent_of", "of": "Nothing", "percent": 1}}},
                    {"history": history, "known": [{"month": "2030-01", "line": "Sales", "amount": 1}]}):
            with self.assertRaises(rp.BadInput):
                rp.forecast(bad)


class Cash13(unittest.TestCase):
    DATA = {"as_of": "2026-12-07", "opening_cash": 100000, "weeks": 4, "minimum_cash": 50000,
            "receivables": [{"name": "Customer A", "amount": 40000, "date": "2026-12-20"}, {"name": "Customer B", "amount": 10000, "date": "2026-11-30"}],
            "payables": [{"name": "Vendor V", "amount": 30000, "date": "2026-12-08"}],
            "recurring": [{"name": "Salaries", "amount": -90000, "every": "month", "day": 31}, {"name": "Card", "amount": -5000, "every": "week", "weekday": 0}],
            "one_off": [{"name": "Tax", "amount": -20000, "date": "2026-12-15"}, {"name": "Refund", "amount": 7000, "date": "2027-02-01"}]}

    def test_weeks(self):
        out = rp.cash13(self.DATA)
        self.assertEqual([(w["in"], w["out"], w["closing"]) for w in out["weeks"]], [(10000, 35000, 75000), (40000, 25000, 90000), (0, 5000, 85000), (0, 95000, -10000)])
        self.assertEqual((out["weeks"][0]["from"], out["weeks"][3]["to"]), ("2026-12-07", "2027-01-03"))
        self.assertEqual(out["lowest"], {"week": 4, "closing": -10000})
        self.assertEqual((out["weeks_below_minimum"], out["first_week_below_zero"], out["after_the_window"]), ([4], 4, 7000))
        self.assertTrue(out["weeks"][0]["items"][0]["overdue"])
        self.assertEqual((out["total_in"], out["total_out"], out["closing_cash"]), (50000, 160000, -10000))

    def test_late_customers(self):
        out = rp.cash13({**self.DATA, "receivable_delay_days": 7})
        self.assertEqual([w["in"] for w in out["weeks"]], [10000, 0, 40000, 0])

    def test_bad_recurring(self):
        with self.assertRaises(rp.BadInput):
            rp.cash13({**self.DATA, "recurring": [{"name": "x", "amount": 1, "every": "year"}]})


if __name__ == "__main__":
    unittest.main()
