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

    def test_nan_infinity_and_a_string_for_lines_are_bad_input_not_a_crash(self):
        base = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [1000]}
        for bad in ({**base, "total": "NaN"}, {**base, "tax_amount": float("inf")}, {**base, "lines": "1000"}, {**base, "lines": [True]}):
            with self.assertRaises(ValueError):
                bc.check(bad)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text(json.dumps({**base, "total": "NaN"}), encoding="utf-8")
            self.assertEqual(bc.main(["--invoice", str(f)]), 2)

    def test_a_non_object_or_a_null_line_is_bad_input_not_a_traceback(self):
        for bad in ([1], None, "x", {"subtotal": 1, "total": 1, "lines": [None]}):
            with self.assertRaises(ValueError):
                bc.check(bad)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text("[1]", encoding="utf-8")
            self.assertEqual(bc.main(["--invoice", str(f)]), 2)

    def test_state_check_matches_the_gstin_state_to_the_place_of_supply(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [1000], "vendor_gstin": "29ABCDE1234F1Z5", "place_of_supply": "Karnataka (29)"}
        self.assertEqual((bc.check({**inv, "tax_kind": "cgst_sgst"})["ok"], bc.check({**inv, "tax_kind": "cgst_sgst"})["expected_tax_kind"]), (True, "cgst_sgst"))
        wrong = bc.check({**inv, "tax_kind": "igst"})
        self.assertEqual((wrong["ok"], wrong["tax_kind_ok"]), (False, False))
        other = bc.check({**inv, "place_of_supply": "Maharashtra (27)", "tax_kind": "igst"})
        self.assertEqual((other["ok"], other["expected_tax_kind"]), (True, "igst"))
        self.assertEqual(bc.check({**inv, "place_of_supply": "27", "tax_kind": "igst"})["ok"], True)
        with self.assertRaises(ValueError):
            bc.check({**inv, "vendor_gstin": "SHORT", "tax_kind": "igst"})
        self.assertNotIn("tax_kind_ok", bc.check({k: v for k, v in inv.items() if k != "place_of_supply"}))  # no state data: not checked

    def test_a_credit_note_is_not_checked_as_a_bill(self):
        with self.assertRaises(ValueError):
            bc.check({"subtotal": -1000, "tax_amount": -180, "total": -1180, "lines": [-1000]})

    def test_total_tolerance_boundary_and_an_inclusive_invoice_with_round_off(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [1000]}
        self.assertTrue(bc.check(inv, "1179.00")["ok"])
        self.assertFalse(bc.check(inv, "1178.99")["ok"])
        round_off = {"subtotal": 847.46, "tax_amount": 152.54, "total": 1000, "adjustment": 0.4, "lines": [999.6]}
        self.assertEqual(bc.check(round_off)["tax_mode"], "inclusive")

    def test_with_tds_the_app_bill_total_is_net_of_tds(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [1000], "tds_rate": 2}
        out = bc.check(inv, "1160.00")
        self.assertEqual((out["tds"], out["expected_bill_total"], out["difference"], out["ok"]), ("20.00", "1160.00", "0.00", True))
        self.assertFalse(bc.check(inv, "1180.00")["ok"])  # the gross total is not what the app shows
        with self.assertRaises(ValueError):
            bc.check({**inv, "tds_rate": 150})

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text(json.dumps({"subtotal": 1, "tax_amount": 0, "total": 1, "lines": [1]}))
            self.assertEqual(bc.main(["--invoice", str(f), "--bill-total", "1"]), 0)
            self.assertEqual(bc.main(["--invoice", str(f), "--bill-total", "9"]), 1)
            self.assertEqual(bc.main(["--invoice", str(Path(d) / "none.json")]), 2)


if __name__ == "__main__":
    unittest.main()
