"""Tests for engine/gst/bill_check.py on made-up invoices.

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
import bill_check as bc  # noqa: E402


class BillCheckTests(unittest.TestCase):
    def test_exclusive_invoice_with_matching_bill(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [600, 400]}
        out = bc.check(inv, "1180.00")
        self.assertEqual((out["tax_mode"], out["ok"], out["difference"]), ("exclusive", True, "0.00"))

    def test_inclusive_invoice(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1000, "lines": [1000]}
        self.assertEqual(bc.check(inv)["tax_mode"], "inclusive")

    def test_rounding_line_is_an_adjustment_not_a_line(self):
        inv = {"subtotal": 999.6, "tax_amount": 179.93, "total": 1180, "adjustment": 0.47, "lines": [999.6]}
        out = bc.check(inv, 1180)
        self.assertEqual((out["tax_mode"], out["ok"]), ("exclusive", True))

    def test_bill_total_more_than_one_off_stops(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [1000]}
        self.assertTrue(bc.check(inv, "1181.00")["ok"])
        out = bc.check(inv, "1181.01")
        self.assertEqual((out["ok"], out["difference"]), (False, "1.01"))

    def test_lines_that_fit_neither_mode_are_unclear(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [700]}
        out = bc.check(inv, 1180)
        self.assertEqual((out["tax_mode"], out["ok"]), ("unclear", False))

    def test_no_tax_invoice_is_exclusive(self):
        inv = {"subtotal": 500, "tax_amount": None, "total": 500, "lines": [500]}
        self.assertEqual(bc.check(inv)["tax_mode"], "exclusive")

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text(json.dumps({"subtotal": 1, "tax_amount": 0, "total": 1, "lines": [1]}))
            self.assertEqual(bc.main(["--invoice", str(f), "--bill-total", "1"]), 0)
            self.assertEqual(bc.main(["--invoice", str(f), "--bill-total", "9"]), 1)
            self.assertEqual(bc.main(["--invoice", str(Path(d) / "none.json")]), 2)


if __name__ == "__main__":
    unittest.main()
