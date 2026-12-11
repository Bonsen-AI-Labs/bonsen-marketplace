"""Tests for engine/tax/gst.py. Every supplier, tax id and number here is made up."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "tax"))
import gst  # noqa: E402


def cli(module, command, data, *more):
    """Run a script the way a skill does: a JSON file in, the printed JSON back."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.json"
        src.write_text(json.dumps(data))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = module.main([command, "--in", str(src), *[str(m) for m in more]])
    return code, json.loads(out.getvalue())


def row(i, tax_id, number, taxable, igst=0, cgst=0, sgst=0, supplier="S"):
    return {"id": i, "supplier_tax_id": tax_id, "supplier": supplier, "invoice_number": number, "date": "2026-11-10",
            "taxable": taxable, "igst": igst, "cgst": cgst, "sgst": sgst}


class Match(unittest.TestCase):
    def setUp(self):
        books = [row("b1", "TAXID-A", "INV/001", 1000, cgst=90, sgst=90),
                 row("b2", "taxid-b", "0042", 2000, igst=360),
                 row("b3", "TAXID-C", "C-7", 500, igst=90),
                 row("b4", "TAXID-D", "D-1", 300, igst=54),
                 row("b5", "TAXID-E", "E-9", 800, cgst=72, sgst=72),
                 row("b6", "", "X-1", 100, igst=18)]
        portal = [row(None, "TAXID-A", "inv-001", 1000.4, cgst=90, sgst=90),       # same number, written another way
                  row(None, "TAXID-B", "42", 2000, igst=300),                      # tax differs
                  row(None, "TAXID-C", "C/7A", 500, igst=90),                      # another number, same amounts
                  row(None, "TAXID-Z", "Z-1", 900, igst=162)]                      # not in the books
        self.out = gst.match({"tolerance": 1, "books": books, "portal": portal})
        self.by = {r["id"]: r for r in self.out["rows"]}

    def test_statuses(self):
        self.assertEqual([self.by[i]["status"] for i in ("b1", "b2", "b3", "b4", "b5", "b6")],
                         ["matched", "amount_mismatch", "probable", "books_only", "books_only", "books_only"])
        self.assertEqual(self.by["b2"]["difference"], {"igst": 60})
        self.assertEqual(self.by["b3"]["portal_invoice_number"], "C/7A")
        self.assertIn("no supplier tax id", self.by["b6"]["why"])
        self.assertEqual(self.by[None]["status"], "portal_only")
        self.assertEqual(self.out["counts"], {"matched": 1, "amount_mismatch": 1, "probable": 1, "books_only": 3, "portal_only": 1})

    def test_credit_totals(self):
        self.assertEqual(self.out["credit_matched"], {"igst": 0, "cgst": 90, "sgst": 90})
        self.assertEqual(self.out["credit_at_risk"], {"igst": 72, "cgst": 72, "sgst": 72})
        self.assertEqual(self.out["credit_to_check"], {"igst": 450, "cgst": 0, "sgst": 0})
        self.assertEqual(self.out["portal_only_tax"], 162)

    def test_a_portal_row_is_used_once(self):
        out = gst.match({"books": [row("b1", "T", "1", 100, igst=18), row("b2", "T", "1", 100, igst=18)], "portal": [row(None, "T", "1", 100, igst=18)]})
        self.assertEqual(sorted(r["status"] for r in out["rows"]), ["books_only", "matched"])


class Return(unittest.TestCase):
    def test_set_off_order(self):
        out = gst.gst_return({"outward": [{"number": "1", "customer_tax_id": "CUST-1", "kind": "b2b", "hsn": "9983", "rate": 18, "taxable": 10000, "cgst": 900, "sgst": 900},
                                          {"number": "2", "customer_tax_id": "CUST-2", "kind": "b2b", "hsn": "9983", "rate": 18, "taxable": 5000, "igst": 900},
                                          {"number": "3", "kind": "export", "hsn": "9983", "rate": 0, "taxable": 20000}],
                              "credit": {"igst": 1200, "cgst": 500, "sgst": 1000}})
        # IGST credit 1,200 pays IGST 900 then CGST 300. CGST credit 500 pays CGST. SGST credit 1,000 pays SGST 900; 100 is left.
        self.assertEqual(out["credit_used"]["igst"], {"igst": 900, "cgst": 300, "sgst": 0})
        self.assertEqual(out["cash_to_pay"], {"igst": 0, "cgst": 100, "sgst": 0, "reverse_charge": 0, "total": 100})
        self.assertEqual(out["credit_carried_forward"], {"igst": 0, "cgst": 0, "sgst": 100})
        self.assertEqual(out["outward_tax"], {"igst": 900, "cgst": 900, "sgst": 900})
        self.assertEqual(out["by_kind"]["export"], {"invoices": 1, "taxable": 20000, "tax": 0})
        self.assertEqual(len(out["by_customer"]), 2)
        self.assertEqual([(h["hsn"], h["rate"], h["taxable"]) for h in out["by_hsn"]], [("9983", 0.0, 20000), ("9983", 18.0, 15000)])

    def test_cgst_credit_never_pays_sgst(self):
        out = gst.gst_return({"outward": [{"number": "1", "customer_tax_id": "C", "taxable": 1000, "cgst": 90, "sgst": 90}], "credit": {"cgst": 500}})
        self.assertEqual(out["cash_to_pay"]["sgst"], 90)
        self.assertEqual(out["credit_carried_forward"]["cgst"], 410)

    def test_reverse_charge_is_paid_in_cash_and_becomes_credit(self):
        out = gst.gst_return({"outward": [], "reverse_charge": {"igst": 180}, "opening_credit": {"igst": 20}})
        self.assertEqual(out["cash_to_pay"]["total"], 180)
        self.assertEqual(out["credit_carried_forward"]["igst"], 200)

    def test_a_credit_note_month_never_makes_input_credit(self):
        note = {"number": "CN-1", "customer_tax_id": "CUST-1", "kind": "b2b", "hsn": "9983", "rate": 18, "taxable": -100, "igst": -18}
        code, month1 = cli(gst, "return", {"outward": [note]})                 # no opening credit, no credit of the month
        self.assertEqual(code, 0)
        self.assertEqual(month1["credit_used"]["igst"], {"igst": 0, "cgst": 0, "sgst": 0})
        self.assertEqual(month1["credit_carried_forward"], {"igst": 0, "cgst": 0, "sgst": 0})
        self.assertEqual(month1["outward_excess_carried_forward"], {"igst": 18, "cgst": 0, "sgst": 0})
        self.assertEqual(month1["cash_to_pay"]["total"], 0)
        self.assertEqual(len(month1["problems"]), 1)
        self.assertIn("not input credit", month1["problems"][0])
        # The next month reads both carried figures, as gst-returns.md says.
        sale = {"number": "9", "customer_tax_id": "CUST-1", "kind": "b2b", "hsn": "9983", "rate": 18, "taxable": 1000, "igst": 180}
        _, month2 = cli(gst, "return", {"outward": [sale], "opening_credit": month1["credit_carried_forward"],
                                        "opening_outward_excess": month1["outward_excess_carried_forward"]})
        self.assertEqual((month2["outward_tax"]["igst"], month2["outward_tax_after_excess"]["igst"]), (180, 162))
        self.assertEqual((month2["cash_to_pay"]["igst"], month2["credit_used"]["igst"]["igst"]), (162, 0))
        self.assertEqual((month2["outward_excess_carried_forward"]["igst"], month2["problems"]), (0, []))

    def test_negative_credit_is_refused(self):
        code, out = cli(gst, "return", {"outward": [], "credit": {"cgst": -50}})
        self.assertEqual((code, out["ok"]), (1, False))

    def test_b2b_without_a_tax_id_is_a_problem(self):
        out = gst.gst_return({"outward": [{"number": "7", "kind": "b2b", "taxable": 100, "igst": 18}]})
        self.assertEqual(out["problems"], ["b2b invoice 7 has no customer tax id"])


if __name__ == "__main__":
    unittest.main()
