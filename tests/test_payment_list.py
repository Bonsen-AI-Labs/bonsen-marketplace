"""Tests for engine/payables/payment_list.py. Every vendor and number here is made up."""

import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "payables"))
import payment_list as pl  # noqa: E402

SMALL = {"max_days_with_agreement": 45, "days_without_agreement": 15, "classes": ["micro", "small"]}


def bill(i, vendor, bill_date, balance, due=None, **more):
    return {"id": i, "vendor": vendor, "bill_number": f"N-{i}", "bill_date": bill_date, "due_date": due, "balance": balance, **more}


def data(bills, **more):
    return {"as_of": "2026-11-28", "currency": "INR", "horizon_days": 7, "small_supplier": SMALL, "bills": bills,
            "vendors": {"Tiny Print": {"class": "micro"}, "Small Tools": {"class": "small", "agreed_days": 60},
                        "Big Cloud": {"class": "none", "payout": {"name": "Big Cloud Ltd", "account_last4": "4321"}}}, **more}


class Plan(unittest.TestCase):
    def test_order_and_legal_limit(self):
        out = pl.plan(data([
            bill("a", "Big Cloud", "2026-11-01", 5000, due="2026-12-01"),          # due in the window
            bill("b", "Big Cloud", "2026-10-01", 7000, due="2026-10-31"),          # overdue
            bill("c", "Tiny Print", "2026-11-05", 1000, due="2026-12-05"),         # no agreement: 15 days, so overdue by law
            bill("d", "Small Tools", "2026-10-20", 2000, due="2026-12-19"),        # agreed 60 days, the law caps it at 45: 4 Dec
            bill("e", "Big Cloud", "2026-11-20", 9000, due="2026-12-20"),          # later
        ]))
        self.assertEqual([r["id"] for r in out["rows"]], ["c", "d", "b", "a", "e"])
        by = {r["id"]: r for r in out["rows"]}
        self.assertEqual((by["c"]["legal_limit"], by["c"]["pay_by"], by["c"]["days_overdue"]), ("2026-11-20", "2026-11-20", 8))
        self.assertEqual(by["d"]["pay_by"], "2026-12-04")
        self.assertEqual([by[i]["decision"] for i in "abcde"], ["pay", "pay", "pay", "pay", "later"])
        self.assertEqual(out["totals"]["pay_now"], 15000)
        self.assertEqual(out["totals"]["later"], 9000)
        self.assertEqual(len(out["alerts"]), 1)
        self.assertIn("Tiny Print", out["alerts"][0])

    def test_cash_limit_pays_in_rank_order(self):
        out = pl.plan(data([bill("a", "Big Cloud", "2026-10-01", 7000, due="2026-10-31"), bill("c", "Tiny Print", "2026-11-05", 1000)], cash_available=5000))
        by = {r["id"]: r for r in out["rows"]}
        self.assertEqual((by["c"]["decision"], by["a"]["decision"]), ("pay", "short"))
        self.assertEqual(out["totals"]["cash_left"], 4000)
        self.assertEqual(out["totals"]["short"], 7000)
        out = pl.plan(data([bill("c", "Tiny Print", "2026-11-05", 1000)], cash_available=5000, keep_cash=4500))
        self.assertEqual((out["rows"][0]["decision"], out["totals"]["cash_left"]), ("short", 500))

    def test_tax_to_withhold_comes_off_the_payment(self):
        out = pl.plan(data([bill("a", "Big Cloud", "2026-10-01", 11800, due="2026-10-31", tax_to_withhold=1000)]))
        self.assertEqual(out["rows"][0]["pay"], 10800)
        self.assertEqual(out["totals"]["tax_to_withhold"], {"INR": 1000})
        with self.assertRaises(pl.BadInput):
            pl.plan(data([bill("a", "Big Cloud", "2026-10-01", 100, tax_to_withhold=200)]))

    def test_holds_and_paid_bills(self):
        out = pl.plan(data([bill("a", "Big Cloud", "2026-10-01", 7000, hold=True, hold_reason="goods not received"), bill("b", "Big Cloud", "2026-10-01", 0)]))
        self.assertEqual(out["rows"], [])
        self.assertEqual((out["held"][0]["id"], out["held"][0]["why"]), ("a", "goods not received"))
        self.assertEqual(out["totals"]["held"], 7000)

    def test_default_terms_when_no_due_date(self):
        out = pl.plan(data([bill("a", "Big Cloud", "2026-11-01", 100)], default_terms_days=10))
        self.assertEqual(out["rows"][0]["due_date"], "2026-11-11")

    def two_bills(self, tmp):
        src, plan = Path(tmp) / "in.json", Path(tmp) / "payment-plan.json"
        src.write_text(json.dumps(data([bill("a", "Big Cloud", "2026-10-01", 7000.5, due="2026-10-31"), bill("b", "Big Cloud", "2026-10-05", 9000, due="2026-11-04")])))
        return src, plan, Path(tmp) / "payout.csv"

    def call(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pl.main([str(a) for a in argv])
        return code, json.loads(out.getvalue())

    def test_the_plan_writes_no_payout_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, plan, payout = self.two_bills(tmp)
            code, out = self.call("plan", "--in", src, "--out", plan)
            self.assertEqual((code, [r["decision"] for r in out["rows"]]), (0, ["pay", "pay"]))
            # The user declines, or the session stops at the question: there is no file for the bank.
            self.assertEqual(sorted(f.name for f in Path(tmp).iterdir()), ["in.json", "payment-plan.json"])
            # The preview cannot write one, even when asked.
            code, out = self.call("plan", "--in", src, "--csv", payout)
            self.assertEqual((code, out["ok"], payout.exists()), (1, False, False))

    def test_only_the_approved_rows_are_exported(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, plan, payout = self.two_bills(tmp)
            self.call("plan", "--in", src, "--out", plan)
            approved = Path(tmp) / "export.json"
            approved.write_text(json.dumps({"plan": json.loads(plan.read_text()), "approved": ["a"]}))     # one of the two
            code, out = self.call("export", "--in", approved, "--csv", payout)
            self.assertEqual((code, out["count"], out["total"]), (0, 1, 7000.5))
            with payout.open() as f:
                rows = list(csv.reader(f))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0][3:5], ["Amount", "Currency"])
            self.assertEqual(rows[1][:6], ["Big Cloud", "Big Cloud Ltd", "4321", "7000.50", "INR", "Big Cloud N-a"])

    def test_export_refuses_what_the_plan_did_not_offer(self):
        plan = pl.plan(data([bill("a", "Big Cloud", "2026-10-01", 7000, due="2026-10-31"), bill("e", "Big Cloud", "2026-11-20", 9000, due="2026-12-20")]))
        for approved in ([], ["e"], ["zz"], ["a", "a"]):                     # nothing, a later bill, an unknown bill, a bill twice
            with self.assertRaises(pl.BadInput):
                pl.export({"plan": plan, "approved": approved})
        self.assertEqual(pl.export({"plan": plan, "approved": ["a"]})["total"], 7000)


class Currencies(unittest.TestCase):
    """Every amount of the plan is in the currency of the cash. No rate is assumed."""

    def two(self, **eur):
        return data([bill("u", "Big Cloud", "2026-10-01", 100, due="2026-10-31"),
                     bill("e", "Far Supplies", "2026-10-02", 200, due="2026-11-01", currency="EUR", **eur)],
                    currency="USD", cash_available=300)

    def test_a_plan_needs_its_currency(self):
        with self.assertRaises(pl.BadInput):
            pl.plan({**data([bill("u", "Big Cloud", "2026-10-01", 100)]), "currency": ""})

    def test_cash_is_never_spent_on_another_currency_at_one_to_one(self):
        out = pl.plan(self.two())
        self.assertEqual([(r["id"], r["decision"], r["pay"], r["currency"]) for r in out["rows"]], [("u", "pay", 100, "USD")])
        (waits,) = out["review"]
        self.assertEqual((waits["id"], waits["decision"], waits["pay"], waits["bill_currency"], waits["net_in_bill_currency"]),
                         ("e", "review", None, "EUR", 200))
        self.assertEqual((out["currency"], out["totals"]["pay_now"], out["totals"]["cash_left"]), ("USD", 100, 200))
        self.assertTrue(any("200 EUR" in a and "USD" in a for a in out["alerts"]))
        with self.assertRaises(pl.BadInput):                       # a bill with no amount in USD is never in the payout file
            pl.export({"plan": out, "approved": ["u", "e"]})

    def test_a_confirmed_amount_is_what_the_plan_spends(self):
        out = pl.plan(self.two(settlement_amount=230))             # a person confirmed: 230 USD pays the 200 EUR
        by = {r["id"]: r for r in out["rows"]}
        self.assertEqual((by["u"]["decision"], by["e"]["decision"], by["e"]["pay"]), ("pay", "short", 230))   # 100 + 230 is above 300
        self.assertEqual(out["totals"]["cash_left"], 200)
        out = pl.plan({**self.two(settlement_amount=180)})
        by = {r["id"]: r for r in out["rows"]}
        self.assertEqual((by["e"]["decision"], by["e"]["pay"], by["e"]["balance"], by["e"]["bill_currency"], by["e"]["currency"]),
                         ("pay", 180, 200, "EUR", "USD"))
        self.assertEqual((out["totals"]["pay_now"], out["totals"]["cash_left"]), (280, 20))
        with tempfile.TemporaryDirectory() as tmp:
            payout = Path(tmp) / "payout.csv"
            done = pl.export({"plan": out, "approved": ["u", "e"]})
            pl.write_csv(payout, done["rows"])
            with payout.open() as f:
                rows = list(csv.DictReader(f))
        self.assertEqual((done["currency"], done["total"]), ("USD", 280))
        self.assertEqual([(r["Amount"], r["Currency"]) for r in rows], [("100.00", "USD"), ("180.00", "USD")])

    def test_tax_withheld_is_never_added_across_currencies(self):
        bills = [bill("u", "Big Cloud", "2026-10-01", 100, due="2026-10-31", tax_to_withhold=10),
                 bill("e", "Far Supplies", "2026-10-02", 200, due="2026-11-01", currency="EUR", tax_to_withhold=20, settlement_amount=198),
                 bill("f", "Far Supplies", "2026-10-03", 50, due="2026-11-01", currency="EUR", tax_to_withhold=5, settlement_amount=50),
                 bill("n", "Big Cloud", "2026-10-04", 70, due="2026-10-31")]
        out = pl.plan(data(bills, currency="USD"))
        by = {r["id"]: r for r in out["rows"]}
        self.assertEqual((by["e"]["tax_to_withhold"], by["e"]["bill_currency"], by["e"]["pay"], by["e"]["currency"]), (20, "EUR", 198, "USD"))
        self.assertEqual(out["totals"]["tax_to_withhold"], {"EUR": 25, "USD": 10})         # the whole plan: never 35
        self.assertEqual(out["totals"]["pay_now"], 90 + 198 + 50 + 70)
        # The rows the user picked: the same rule.
        self.assertEqual(pl.export({"plan": out, "approved": ["u", "e"]})["tax_to_withhold"], {"EUR": 20, "USD": 10})
        self.assertEqual(pl.export({"plan": out, "approved": ["e", "f"]})["tax_to_withhold"], {"EUR": 25})
        self.assertEqual(pl.export({"plan": out, "approved": ["n"]})["tax_to_withhold"], {})

    def test_a_settlement_amount_is_only_for_another_currency(self):
        with self.assertRaises(pl.BadInput):
            pl.plan(data([bill("u", "Big Cloud", "2026-10-01", 100, settlement_amount=90)]))
        with self.assertRaises(pl.BadInput):                       # a plan saved before currencies cannot be exported
            pl.export({"plan": {"as_of": "2026-11-28", "rows": [{"id": "u", "decision": "pay", "pay": 100}]}, "approved": ["u"]})


if __name__ == "__main__":
    unittest.main()
