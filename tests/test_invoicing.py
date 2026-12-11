"""Tests for engine/receivables/invoicing.py and render_invoice.py. Every customer, rate and number here is made up."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "receivables"))
import invoicing as inv  # noqa: E402
import render_invoice  # noqa: E402

def cli(module, command, data, *more):
    """Run a script the way a skill does: a JSON file in, the printed JSON back."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.json"
        src.write_text(json.dumps(data))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = module.main([command, "--in", str(src), *[str(m) for m in more]])
    return code, json.loads(out.getvalue())


NUMBERING = {"pattern": "{prefix}{fy2}{seq:03d}", "prefix": "INV", "year_start_month": 4, "last_number": "INV26041", "last_date": "2026-10-31"}


class Build(unittest.TestCase):
    def test_lines_tax_adjustments_total_and_due_date(self):
        out = inv.build({"date": "2026-11-28", "terms_days": 30, "currency": "USD",
                         "lines": [{"description": "Design work", "quantity": 12.5, "rate": 48, "tax_percent": 10},
                                   {"description": "Hosting", "quantity": 1, "rate": 99.99}],
                         "adjustments": [{"description": "Credit for tools", "amount": -25}, {"description": "Not this time", "amount": -10, "apply": False}],
                         "numbering": NUMBERING})
        self.assertEqual([(x["amount"], x["tax"]) for x in out["lines"]], [(600, 60), (99.99, 0)])
        self.assertEqual((out["subtotal"], out["tax"], out["adjustment_total"], out["total"]), (699.99, 60, -25, 734.99))
        self.assertEqual(out["due_date"], "2026-12-28")
        self.assertEqual((out["number"], out["sequence"]), ("INV26042", 42))
        self.assertEqual(len(out["adjustments"]), 1)

    def test_quantity_rule_and_its_check(self):
        rule = {"base": 160, "deduct": [{"name": "day off", "per_unit": 7.5, "units": 2}],
                "check": {"stated": 140, "base": 150, "deduct": [{"name": "day off", "per_unit": 5, "units": 2}]}}
        out = inv.build({"date": "2026-11-28", "lines": [{"description": "Hours", "rate": 50, "quantity_rule": rule}]})
        self.assertEqual((out["lines"][0]["quantity"], out["total"]), (145, 7250))
        self.assertEqual(out["lines"][0]["quantity_working"], {"base": 160, "deduct": [{"name": "day off", "amount": 15}]})
        self.assertNotIn("number", out)
        rule["check"]["stated"] = 145
        with self.assertRaises(inv.BadInput) as e:
            inv.build({"date": "2026-11-28", "lines": [{"rate": 50, "quantity_rule": rule}]})
        self.assertIn("inputs disagree", str(e.exception))

    def test_numbering_restarts_in_a_new_year_and_keeps_the_width(self):
        base = {"lines": [{"quantity": 1, "rate": 1}]}
        self.assertEqual(inv.build({**base, "date": "2027-04-02", "numbering": NUMBERING})["number"], "INV27001")
        self.assertEqual(inv.build({**base, "date": "2027-03-31", "numbering": NUMBERING})["number"], "INV26042")
        first = {"pattern": "{prefix}/{fy4}/{mm}/{seq:04d}", "prefix": "S", "year_start_month": 1}
        self.assertEqual(inv.build({**base, "date": "2026-11-28", "numbering": first})["number"], "S/2026/11/0001")
        monthly = {**first, "last_number": "S/2026/11/0007", "last_date": "2026-11-03"}
        self.assertEqual(inv.build({**base, "date": "2026-11-28", "numbering": monthly})["number"], "S/2026/11/0008")
        self.assertEqual(inv.build({**base, "date": "2026-12-01", "numbering": monthly})["number"], "S/2026/12/0001")
        with self.assertRaises(inv.BadInput):
            inv.build({**base, "date": "2026-11-28", "numbering": {**NUMBERING, "last_number": "X-1"}})

    def test_rounding_and_bad_input(self):
        out = inv.build({"date": "2026-11-28", "round_total": "unit", "lines": [{"quantity": 3, "rate": 33.35, "tax_percent": 18}]})
        self.assertEqual((out["total"], out["rounding"]), (118, -0.06))
        for bad in ({"date": "2026-11-28", "lines": []}, {"date": "2026-11-28", "lines": [{"rate": 5}]},
                    {"date": "2026-11-28", "lines": [{"quantity": 1, "rate": 5}], "adjustments": [{"amount": -9}]}):
            with self.assertRaises(inv.BadInput):
                inv.build(bad)


class Aging(unittest.TestCase):
    def test_buckets_totals_and_reminders(self):
        out = inv.aging({"as_of": "2026-11-28", "reminder_stages": [{"name": "gentle", "from_days_overdue": 3}, {"name": "firm", "from_days_overdue": 30}],
                         "invoices": [{"id": "1", "customer": "Arc Ltd", "number": "INV1", "due_date": "2026-12-05", "balance": 100, "currency": "USD"},
                                      {"id": "2", "customer": "Arc Ltd", "number": "INV2", "due_date": "2026-11-20", "balance": 200, "currency": "USD"},
                                      {"id": "3", "customer": "Bay Co", "number": "INV3", "due_date": "2026-10-01", "balance": 300, "currency": "USD", "last_reminder_stage": "firm"},
                                      {"id": "4", "customer": "Bay Co", "number": "INV4", "due_date": "2026-08-01", "balance": 50, "currency": "EUR", "last_reminder_stage": "gentle"},
                                      {"id": "5", "customer": "Bay Co", "number": "INV5", "due_date": "2026-08-01", "balance": 0}]})
        by = {r["id"]: r for r in out["rows"]}
        self.assertEqual([by[i]["bucket"] for i in "1234"], ["current", "1-30", "31-60", "90+"])
        self.assertEqual(out["reminders"], ["4", "2"])                      # 3 already had the firm reminder
        self.assertEqual(out["totals"]["USD"]["overdue"], 500)
        self.assertEqual(out["totals"]["EUR"]["total"], 50)
        self.assertNotIn("5", by)


class Receipts(unittest.TestCase):
    INVOICES = [{"id": "1", "customer": "Arc Ltd", "number": "INV1", "due_date": "2026-11-01", "balance": 1000},
                {"id": "2", "customer": "Arc Ltd", "number": "INV2", "due_date": "2026-11-15", "balance": 500},
                {"id": "3", "customer": "Bay Co", "number": "INV3", "due_date": "2026-11-10", "balance": 2000, "aliases": ["BAYCO"]},
                {"id": "4", "customer": "Cove Inc", "number": "INV4", "due_date": "2026-11-12", "balance": 750},
                {"id": "5", "customer": "Dune LLC", "number": "INV5", "due_date": "2026-11-12", "balance": 750}]

    def run_one(self, amount, narration="", **more):
        out = inv.receipts({"invoices": self.INVOICES, "receipts": [{"id": "r", "amount": amount, "narration": narration}], **more})
        return out["rows"][0]

    def test_exact_and_two_invoices_of_one_customer(self):
        self.assertEqual(self.run_one(2000)["invoices"], ["3"])
        row = self.run_one(1500)
        self.assertEqual((row["status"], row["invoices"], row["how"]), ("matched", ["1", "2"], "exact"))

    def test_short_by_tax_withheld_or_a_bank_charge(self):
        row = self.run_one(1800, withheld_percents=[10])
        self.assertEqual((row["invoices"], row["how"], row["difference"], row["withheld_percent"]), (["3"], "less tax withheld", 200, 10.0))
        row = self.run_one(1985, max_bank_charge=20)
        self.assertEqual((row["invoices"], row["how"], row["difference"]), (["3"], "less bank charge", 15))
        self.assertEqual(self.run_one(1985)["status"], "unmatched")

    def test_two_candidates_go_to_review_unless_the_narration_names_one(self):
        row = self.run_one(750)
        self.assertEqual((row["status"], sorted(row["candidates"])), ("review", [["4"], ["5"]]))
        row = self.run_one(750, "NEFT DUNE LLC 99812")
        self.assertEqual((row["status"], row["invoices"], row["named_in_narration"]), ("matched", ["5"], True))
        self.assertEqual(self.run_one(2000, "INWARD BAYCO PAYMENT")["invoices"], ["3"])

    def test_a_match_stays_in_one_currency(self):
        invoices = [{"id": "u", "customer": "Acme", "number": "A1", "due_date": "2026-11-01", "balance": 100, "currency": "USD"},
                    {"id": "e", "customer": "Acme", "number": "A2", "due_date": "2026-11-05", "balance": 200, "currency": "EUR"}]
        # 100 dollars and 200 euros are not 300 of anything.
        _, out = cli(inv, "receipts", {"invoices": invoices, "receipts": [{"id": "r", "amount": 300, "customer": "Acme"}]})
        row = out["rows"][0]
        self.assertEqual((row["status"], out["matched"], sorted(out["still_open"])), ("review", 0, ["e", "u"]))
        self.assertIn("names no currency", row["why"])
        # The same receipt with its currency known: still no single-currency set makes 300.
        _, out = cli(inv, "receipts", {"invoices": invoices, "receipts": [{"id": "r", "amount": 300, "customer": "Acme", "currency": "USD"}]})
        self.assertEqual((out["rows"][0]["status"], sorted(out["still_open"])), ("review", ["e", "u"]))
        # A valid split: two invoices of one customer in one currency.
        both_usd = [invoices[0], {**invoices[1], "currency": "USD"}]
        _, out = cli(inv, "receipts", {"invoices": both_usd, "receipts": [{"id": "r", "amount": 300, "currency": "USD"}]})
        row = out["rows"][0]
        self.assertEqual((row["status"], row["invoices"], row["currency"], out["still_open"]), ("matched", ["u", "e"], "USD", []))
        # The books' currency fills in for a receipt and invoices that name none.
        plain = [{k: v for k, v in i.items() if k != "currency"} for i in invoices]
        _, out = cli(inv, "receipts", {"currency": "INR", "invoices": plain, "receipts": [{"id": "r", "amount": 300}]})
        self.assertEqual((out["rows"][0]["status"], out["rows"][0]["currency"]), ("matched", "INR"))
        # A euro receipt never takes a dollar invoice of the same amount.
        _, out = cli(inv, "receipts", {"invoices": invoices, "receipts": [{"id": "r", "amount": 100, "currency": "EUR"}]})
        self.assertEqual((out["rows"][0]["status"], sorted(out["still_open"])), ("unmatched", ["e", "u"]))

    def test_a_named_payer_stays_with_its_receipt(self):
        invoices = [{"id": "a", "customer": "Acme", "number": "A1", "due_date": "2026-11-01", "balance": 90, "currency": "USD"},
                    {"id": "b", "customer": "Beta", "number": "B1", "due_date": "2026-11-01", "balance": 100, "currency": "USD"}]
        receipt = {"id": "r", "amount": 100, "currency": "USD", "customer": "Acme"}
        _, out = cli(inv, "receipts", {"invoices": invoices, "receipts": [receipt]})
        row = out["rows"][0]
        self.assertEqual((row["status"], row["customer"], out["matched"], sorted(out["still_open"])), ("review", "Acme", 0, ["a", "b"]))
        self.assertNotIn("invoices", row)
        self.assertEqual(row["candidates"], [["b"]])                  # shown as a lead for the person, never matched
        self.assertNotIn("named_in_narration", row)
        # The same holds when only the narration names the payer.
        _, out = cli(inv, "receipts", {"invoices": invoices, "receipts": [{"id": "r", "amount": 100, "currency": "USD", "narration": "TRANSFER FROM ACME 7781"}]})
        self.assertEqual((out["rows"][0]["status"], sorted(out["still_open"])), ("review", ["a", "b"]))
        # The evidence is for the invoice that was matched.
        _, out = cli(inv, "receipts", {"invoices": invoices, "receipts": [{**receipt, "amount": 90}, {"id": "r2", "amount": 100, "currency": "USD"}]})
        self.assertEqual([(r["status"], r["invoices"], r["matched_on"], r["named_in_narration"]) for r in out["rows"]],
                         [("matched", ["a"], "customer on the receipt", False), ("matched", ["b"], "amount only", False)])
        # A customer with nothing unpaid is not swapped for another one.
        _, out = cli(inv, "receipts", {"invoices": invoices, "receipts": [{**receipt, "customer": "Gamma"}]})
        self.assertEqual((out["rows"][0]["status"], sorted(out["still_open"])), ("review", ["a", "b"]))

    def test_settled_amount_gives_the_exchange_rate(self):
        out = inv.receipts({"invoices": self.INVOICES, "receipts": [{"id": "r", "amount": 2000, "settled_amount": 168530.5}]})
        self.assertEqual((out["rows"][0]["settled_amount"], out["rows"][0]["rate"]), (168530.5, 84.26525))

    def test_an_invoice_is_used_once(self):
        out = inv.receipts({"invoices": self.INVOICES, "receipts": [{"id": "r1", "amount": 2000}, {"id": "r2", "amount": 2000}]})
        self.assertEqual([r["status"] for r in out["rows"]], ["matched", "unmatched"])
        self.assertEqual(out["still_open"], ["1", "2", "4", "5"])


class Render(unittest.TestCase):
    SPEC = {"title": "INVOICE", "number": "INV26042", "date": "2026-11-28", "due_date": "2026-12-28", "currency_symbol": "$",
            "seller": {"name": "Maple Studio", "lines": ["1 Hill Road", "Springfield"], "ids": [{"label": "Tax ID", "value": "TX-000"}]},
            "buyer": {"name": "Arc Ltd", "lines": ["9 River Street"]},
            "lines": [{"description": "Design work\nNovember", "quantity": 30, "unit": "days", "rate": 90, "amount": 2700}],
            "totals": [{"label": "Sub total", "amount": 2700}, {"label": "Credit", "amount": -25}, {"label": "Total", "amount": 2675, "bold": True}],
            "notes": ["Thank you."], "payment": {"lines": ["Account name: Maple Studio", "Account ending: 0000"]}, "footer": "Made-up test invoice"}

    @unittest.skipIf(render_invoice.canvas is None, "reportlab is not installed")
    def test_writes_a_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "spec.json", Path(tmp) / "inv.pdf"
            src.write_text(json.dumps(self.SPEC))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(render_invoice.main(["--in", str(src), "--out", str(dst)]), 0)
            self.assertEqual(json.loads(out.getvalue())["pages"], 1)
            self.assertEqual(dst.read_bytes()[:5], b"%PDF-")

    @unittest.skipIf(render_invoice.canvas is None, "reportlab is not installed")
    def test_many_lines_take_more_pages_and_a_missing_number_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = {**self.SPEC, "lines": self.SPEC["lines"] * 60}
            self.assertGreater(render_invoice.render(spec, str(Path(tmp) / "long.pdf"))["pages"], 1)
            src = Path(tmp) / "bad.json"
            src.write_text(json.dumps({k: v for k, v in self.SPEC.items() if k != "number"}))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(render_invoice.main(["--in", str(src), "--out", str(Path(tmp) / "x.pdf")]), 1)

    def test_money_format(self):
        self.assertEqual(render_invoice.money(-25, "$"), "-$25.00")
        self.assertEqual(render_invoice.money(1234567.5, "₹"), "₹1,234,567.50")


if __name__ == "__main__":
    unittest.main()
