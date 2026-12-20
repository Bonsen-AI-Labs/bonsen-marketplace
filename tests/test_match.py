"""Tests for engine/bank/match.py on made-up bank lines and bills.

Run: python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine" / "bank"))
import match as mt  # noqa: E402


def line(id, amount, desc, direction="out", date="2030-05-20"):
    return {"id": id, "date": date, "amount": amount, "direction": direction, "description": desc}


def bill(id, vendor, balance, date="2030-05-01", tds=None):
    return {"id": id, "vendor": vendor, "number": f"N-{id}", "date": date, "balance": balance, **({"tds": tds} if tds else {})}


RENT_RULE = {"contains": "ACME", "kind": "expense", "account": "Rent"}


class MatchTests(unittest.TestCase):
    def test_a_line_that_pays_a_bill_is_matched_never_coded_even_when_a_rule_fits(self):
        out = mt.match({"lines": [line("L1", 5000, "NEFT ACME SUPPLIES 123")], "bills": [bill("B1", "Acme Supplies Pvt Ltd", 5000)], "rules": [RENT_RULE]})
        self.assertEqual(out["proposals"], [{"line_id": "L1", "kind": "vendor_payment", "bills": [{"id": "B1", "amount": "5000.00"}], "why": "pays Acme Supplies Pvt Ltd B1"}])
        self.assertEqual(out["open"], [])

    def test_payment_net_of_tds_matches_and_reports_the_tds(self):
        out = mt.match({"lines": [line("L1", 9000, "ACME SUPPLIES")], "bills": [bill("B1", "Acme Supplies", 10000, tds=1000)]})
        self.assertEqual(out["proposals"][0]["bills"], [{"id": "B1", "amount": "9000.00", "tds": "1000.00"}])

    def test_alias_names_the_vendor(self):
        out = mt.match({"lines": [line("L1", 700, "UPI/OFFICESPACE/RENT")], "bills": [bill("B1", "Office Space Co", 700)],
                        "vendor_aliases": {"OFFICESPACE": "Office Space Co"}})
        self.assertEqual(out["proposals"][0]["kind"], "vendor_payment")

    def test_exact_amount_before_net_then_oldest_bill(self):
        bills = [bill("NEW", "Acme", 1000, date="2030-05-10"), bill("OLD", "Acme", 1000, date="2030-04-01"), bill("NET", "Acme", 1100, date="2030-03-01", tds=100)]
        out = mt.match({"lines": [line("L1", 1000, "ACME")], "bills": bills})
        self.assertEqual(out["proposals"][0]["bills"][0]["id"], "OLD")

    def test_bill_after_the_payment_date_is_not_a_candidate(self):
        out = mt.match({"lines": [line("L1", 1000, "ACME", date="2030-05-01")], "bills": [bill("B1", "Acme", 1000, date="2030-05-02")]})
        self.assertEqual(out["proposals"], [])
        self.assertIn("no amount or date fits", out["open"][0]["reason"])

    def test_one_payment_covers_several_bills_of_one_vendor(self):
        bills = [bill("B1", "Acme", 300), bill("B2", "Acme", 450), bill("B3", "Acme", 999), bill("X", "Other Co", 750)]
        out = mt.match({"lines": [line("L1", 750, "ACME")], "bills": bills})
        self.assertEqual([b["id"] for b in out["proposals"][0]["bills"]], ["B1", "B2"])

    def test_a_bill_is_never_used_twice(self):
        out = mt.match({"lines": [line("L1", 500, "ACME"), line("L2", 500, "ACME")], "bills": [bill("B1", "Acme", 500)]})
        self.assertEqual(len(out["proposals"]), 1)
        self.assertEqual(out["open"][0]["line_id"], "L2")

    def test_a_vendor_word_inside_another_word_does_not_match(self):
        out = mt.match({"lines": [line("L1", 500, "PAYMENT TO ACMEX")], "bills": [bill("B1", "Acme", 500)]})
        self.assertEqual(out["open"][0]["reason"], "no bill, invoice or rule matched")

    def test_vendor_named_with_no_fitting_amount_stays_open_instead_of_coded(self):
        out = mt.match({"lines": [line("L1", 123, "ACME")], "bills": [bill("B1", "Acme", 500)], "rules": [RENT_RULE]})
        self.assertEqual((out["proposals"], out["open"][0]["line_id"]), ([], "L1"))

    def test_money_in_pays_invoices_and_rules_code_the_rest_by_direction(self):
        data = {"lines": [line("L1", 2000, "NEFT BETA TRADERS", "in"), line("L2", 40, "BANK CHARGES"), line("L3", 40, "BANK CHARGES", "in")],
                "invoices": [{"id": "I1", "customer": "Beta Traders LLP", "number": "S-1", "date": "2030-05-01", "balance": 2000}],
                "rules": [{"contains": "bank charges", "direction": "out", "kind": "expense", "account": "Bank Charges"}]}
        out = mt.match(data)
        self.assertEqual([(p["line_id"], p["kind"]) for p in out["proposals"]], [("L1", "customer_payment"), ("L2", "expense")])
        self.assertEqual(out["proposals"][1]["account"], "Bank Charges")
        self.assertEqual(out["open"][0]["line_id"], "L3")
        self.assertEqual(out["totals"], {"lines": 3, "proposed": 2, "open": 1, "in": "2040.00", "out": "40.00", "open_amount": "40.00",
                                         "by_kind": {"customer_payment": {"count": 1, "amount": "2000.00"}, "expense": {"count": 1, "amount": "40.00"}}})

    def test_same_input_gives_the_same_output(self):
        data = {"lines": [line("L2", 450, "ACME", date="2030-05-21"), line("L1", 300, "ACME")], "bills": [bill("B1", "Acme", 300), bill("B2", "Acme", 450)]}
        self.assertEqual(json.dumps(mt.match(data)), json.dumps(mt.match(json.loads(json.dumps(data)))))

    def test_bad_input_exits_2(self):
        for bad in ({"lines": [line("L1", -5, "X")]}, {"lines": [line("L1", 5, "X", "sideways")]}, {"lines": [line("L1", "NaN", "X")]},
                    {"lines": [line("L1", 5, "X"), line("L1", 6, "Y")]}, {"bills": [bill("B1", "Acme", 100, tds=200)]}, []):
            with self.assertRaises(ValueError):
                mt.match(bad)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as printed:
            f = Path(d) / "in.json"
            f.write_text(json.dumps({"lines": [line("L1", 5, "X", date="2030-13-01")]}), encoding="utf-8")
            self.assertEqual(mt.main([str(f)]), 2)
        self.assertEqual(json.loads(printed.getvalue())["reason"], "bad_input")


if __name__ == "__main__":
    unittest.main()
