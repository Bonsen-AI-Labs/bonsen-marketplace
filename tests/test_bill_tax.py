"""Tests for engine/gst/bill_tax.py on made-up invoices.

Run: python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine" / "gst"))
import bill_tax as bt  # noqa: E402


def inv(gstin="29AAAAA0000A1Z5", subtotal=1000, tax=180, total=1180):
    return {"gstin": gstin, "company_state": "29", "subtotal": subtotal, "tax_amount": tax, "total": total}


class BillTaxTests(unittest.TestCase):
    def test_same_state_is_cgst_sgst_and_other_state_igst_from_the_invoice_gstin(self):
        self.assertEqual(bt.pick(inv()), {"overseas": False, "tax_kind": "cgst_sgst", "rate": 18, "source_state": "29",
                                          "source_state_short": "KA", "remainder": "0.00", "adjustment": "0.00"})
        other = bt.pick(inv(gstin="27AAAAA0000A1Z5"))
        self.assertEqual((other["tax_kind"], other["source_state"], other["source_state_short"]), ("igst", "27", "MH"))

    def test_untaxed_fees_are_a_remainder_line(self):
        out = bt.pick(inv(subtotal=1000, tax=50, total=1400))
        self.assertEqual((out["rate"], out["remainder"], out["adjustment"]), (5, "350.00", "0.00"))

    def test_round_off_is_an_adjustment_under_one(self):
        # 18% of 999.97 is 179.9946: the app adds 90.00 + 90.00; the invoice rounds its total up to 1180
        out = bt.pick(inv(subtotal="999.97", tax="179.99", total=1180))
        self.assertEqual((out["remainder"], out["adjustment"]), ("0.00", "0.03"))
        # CGST and SGST are rounded per half: 9% of 100.05 is 9.0045 -> 9.00 each, where IGST 18% gives 18.01
        self.assertEqual(bt.pick(inv(subtotal="100.05", tax="18.01", total="118.06"))["adjustment"], "0.01")
        self.assertEqual(bt.pick(inv(gstin="27AAAAA0000A1Z5", subtotal="100.05", tax="18.01", total="118.06"))["adjustment"], "0.00")

    def test_no_gstin_or_a_99_gstin_is_overseas_and_untaxed(self):
        for gstin in ("", None, "9917USA00000OSD"):
            self.assertEqual(bt.pick(inv(gstin=gstin)), {"overseas": True, "tax_kind": None})

    def test_figures_that_fit_no_rate_exit_1(self):
        self.assertEqual(bt.pick(inv(tax=77))["reason"], "no_rate")
        self.assertEqual(bt.pick(inv(total=1100))["reason"], "total_short")
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text(json.dumps(inv(tax=77)), encoding="utf-8")
            self.assertEqual(bt.main([str(f)]), 1)
            f.write_text(json.dumps(inv()), encoding="utf-8")
            self.assertEqual(bt.main([str(f)]), 0)

    def test_missing_tax_is_zero_only_when_the_total_is_the_subtotal(self):
        self.assertEqual(bt.pick(inv(tax=None, total=1000))["rate"], 0)
        with self.assertRaises(ValueError):
            bt.pick(inv(tax=None, total=1180))

    def test_bad_input_exits_2(self):
        for bad in (inv(gstin="29SHORT"), {**inv(), "company_state": "Karnataka"}, inv(subtotal="NaN"), []):
            with self.assertRaises(ValueError):
                bt.pick(bad)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text("[]", encoding="utf-8")
            self.assertEqual(bt.main([str(f)]), 2)


if __name__ == "__main__":
    unittest.main()
