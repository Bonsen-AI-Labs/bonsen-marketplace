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
    return {"as_of": "2026-11-28", "horizon_days": 7, "small_supplier": SMALL, "bills": bills,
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
        self.assertEqual(out["totals"]["tax_to_withhold"], 1000)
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

    def test_csv_has_only_the_bills_to_pay(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "in.json", Path(tmp) / "pay.csv"
            src.write_text(json.dumps(data([bill("a", "Big Cloud", "2026-10-01", 7000.5, due="2026-10-31"), bill("e", "Big Cloud", "2026-11-20", 9000, due="2026-12-20")])))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pl.main(["plan", "--in", str(src), "--csv", str(dst)]), 0)
            with dst.open() as f:
                rows = list(csv.reader(f))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1][:5], ["Big Cloud", "Big Cloud Ltd", "4321", "7000.50", "Big Cloud N-a"])


if __name__ == "__main__":
    unittest.main()
