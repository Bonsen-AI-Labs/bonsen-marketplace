"""Tests for engine/ap/bill.py (key, gst, check) on made-up bills.

Run: python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine" / "ap"))
import bill  # noqa: E402

G = "29ABCDE1234F1Z5"


class RequestKeyTests(unittest.TestCase):
    def test_a_gstin_vendor_key_is_gstin_and_normalised_bill_number(self):
        self.assertEqual(bill.bill_key(G, None, "INV/2026 -- 17"), "29abcde1234f1z5-inv-2026-17")

    def test_same_input_same_key_and_different_bill_numbers_differ(self):
        self.assertEqual(bill.bill_key(G, None, "INV-1"), bill.bill_key(G, "ignored", "inv-1"))
        self.assertNotEqual(bill.bill_key(G, None, "INV-1"), bill.bill_key(G, None, "INV-2"))

    def test_a_vendor_without_a_gstin_uses_a_name_hash_so_long_names_never_collide(self):
        a = "Acme Industrial and Trading Company Private Limited"
        b = "Acme Industrial and Trading Company Private Limited Mumbai"
        ka, kb = bill.bill_key(None, a, "INV-1"), bill.bill_key(None, b, "INV-1")
        self.assertNotEqual(ka, kb)
        self.assertNotEqual(bill.bill_key(None, a, "INV-1"), bill.bill_key(None, a, "INV-2"))
        self.assertEqual(bill.bill_key(None, a, "INV-1"), bill.bill_key(None, "  ACME industrial, and trading company  PRIVATE limited ", "inv-1"))  # normalised name
        self.assertTrue(ka.startswith("n") and " " not in ka)

    def test_a_long_bill_number_is_cut_with_a_hash_of_the_whole_number(self):
        n1, n2 = "INVOICE-2026-27-NORTH-REGION-0000000001", "INVOICE-2026-27-NORTH-REGION-0000000002"
        k1, k2 = bill.bill_key(G, None, n1), bill.bill_key(G, None, n2)
        self.assertLessEqual(len(k1), bill.MAX)
        self.assertNotEqual(k1, k2)
        self.assertLessEqual(len(f"fo-{k1}"), 43)

    def test_bad_input_is_refused(self):
        for args in ((G, None, "---"), ("SHORT", None, "INV-1"), (None, None, "INV-1"), (None, "!!!", "INV-1")):
            with self.assertRaises(ValueError):
                bill.bill_key(*args)

    def test_cli_prints_every_key_and_exits_2_on_bad_input(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(bill.main(["key", "--bill-number", "INV-1", "--gstin", G]), 0)
        got = json.loads(out.getvalue())
        self.assertEqual((got["vendor_key"], got["pdf_key"], got["reference_number"]), ("vendor-" + G.lower(), got["key"] + "-pdf", "fo-" + got["key"]))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(bill.main(["key", "--bill-number", "INV-1"]), 2)


def inv(gstin="29AAAAA0000A1Z5", subtotal=1000, tax=180, total=1180):
    return {"gstin": gstin, "company_state": "29", "subtotal": subtotal, "tax_amount": tax, "total": total}


class BillTaxTests(unittest.TestCase):
    def test_same_state_is_cgst_sgst_and_other_state_igst_from_the_invoice_gstin(self):
        self.assertEqual(bill.pick(inv()), {"overseas": False, "tax_kind": "cgst_sgst", "rate": 18, "source_state": "29",
                                          "source_state_short": "KA", "remainder": "0.00", "adjustment": "0.00"})
        other = bill.pick(inv(gstin="27AAAAA0000A1Z5"))
        self.assertEqual((other["tax_kind"], other["source_state"], other["source_state_short"]), ("igst", "27", "MH"))

    def test_untaxed_fees_are_a_remainder_line(self):
        out = bill.pick(inv(subtotal=1000, tax=50, total=1400))
        self.assertEqual((out["rate"], out["remainder"], out["adjustment"]), (5, "350.00", "0.00"))

    def test_round_off_is_an_adjustment_under_one(self):
        # 18% of 999.97 is 179.9946: the app adds 90.00 + 90.00; the invoice rounds its total up to 1180
        out = bill.pick(inv(subtotal="999.97", tax="179.99", total=1180))
        self.assertEqual((out["remainder"], out["adjustment"]), ("0.00", "0.03"))
        # CGST and SGST are rounded per half: 9% of 100.05 is 9.0045 -> 9.00 each, where IGST 18% gives 18.01
        self.assertEqual(bill.pick(inv(subtotal="100.05", tax="18.01", total="118.06"))["adjustment"], "0.01")
        self.assertEqual(bill.pick(inv(gstin="27AAAAA0000A1Z5", subtotal="100.05", tax="18.01", total="118.06"))["adjustment"], "0.00")

    def test_no_gstin_or_a_99_gstin_is_overseas_and_untaxed(self):
        for gstin in ("", None, "9917USA00000OSD"):
            self.assertEqual(bill.pick(inv(gstin=gstin)), {"overseas": True, "tax_kind": None})

    def test_figures_that_fit_no_rate_exit_1(self):
        self.assertEqual(bill.pick(inv(tax=77))["reason"], "no_rate")
        self.assertEqual(bill.pick(inv(total=1100))["reason"], "total_short")
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text(json.dumps(inv(tax=77)), encoding="utf-8")
            self.assertEqual(bill.main(["gst", str(f)]), 1)
            f.write_text(json.dumps(inv()), encoding="utf-8")
            self.assertEqual(bill.main(["gst", str(f)]), 0)

    def test_missing_tax_is_zero_only_when_the_total_is_the_subtotal(self):
        self.assertEqual(bill.pick(inv(tax=None, total=1000))["rate"], 0)
        with self.assertRaises(ValueError):
            bill.pick(inv(tax=None, total=1180))

    def test_bad_input_exits_2(self):
        for bad in (inv(gstin="29SHORT"), {**inv(), "company_state": "Karnataka"}, inv(subtotal="NaN"), []):
            with self.assertRaises(ValueError):
                bill.pick(bad)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text("[]", encoding="utf-8")
            self.assertEqual(bill.main(["gst", str(f)]), 2)


class BillCheckTests(unittest.TestCase):
    def test_exclusive_invoice_with_matching_bill(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [600, 400]}
        out = bill.check(inv, "1180.00")
        self.assertEqual((out["tax_mode"], out["ok"], out["difference"]), ("exclusive", True, "0.00"))

    def test_inclusive_invoice(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1000, "lines": [1000]}
        self.assertEqual(bill.check(inv)["tax_mode"], "inclusive")

    def test_rounding_line_is_an_adjustment_not_a_line(self):
        inv = {"subtotal": 999.6, "tax_amount": 179.93, "total": 1180, "adjustment": 0.47, "lines": [999.6]}
        out = bill.check(inv, 1180)
        self.assertEqual((out["tax_mode"], out["ok"]), ("exclusive", True))

    def test_bill_total_more_than_one_off_stops(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [1000]}
        self.assertTrue(bill.check(inv, "1181.00")["ok"])
        out = bill.check(inv, "1181.01")
        self.assertEqual((out["ok"], out["difference"]), (False, "1.01"))

    def test_lines_that_fit_neither_mode_are_unclear(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [700]}
        out = bill.check(inv, 1180)
        self.assertEqual((out["tax_mode"], out["ok"]), ("unclear", False))

    def test_no_tax_invoice_is_exclusive(self):
        inv = {"subtotal": 500, "tax_amount": None, "total": 500, "lines": [500]}
        self.assertEqual(bill.check(inv)["tax_mode"], "exclusive")

    def test_nan_infinity_and_a_string_for_lines_are_bad_input_not_a_crash(self):
        base = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [1000]}
        for bad in ({**base, "total": "NaN"}, {**base, "tax_amount": float("inf")}, {**base, "lines": "1000"}, {**base, "lines": [True]}):
            with self.assertRaises(ValueError):
                bill.check(bad)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text(json.dumps({**base, "total": "NaN"}), encoding="utf-8")
            self.assertEqual(bill.main(["check", "--invoice", str(f)]), 2)

    def test_a_non_object_or_a_null_line_is_bad_input_not_a_traceback(self):
        for bad in ([1], None, "x", {"subtotal": 1, "total": 1, "lines": [None]}):
            with self.assertRaises(ValueError):
                bill.check(bad)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text("[1]", encoding="utf-8")
            self.assertEqual(bill.main(["check", "--invoice", str(f)]), 2)

    def test_state_check_matches_the_gstin_state_to_the_place_of_supply(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [1000], "vendor_gstin": "29ABCDE1234F1Z5", "place_of_supply": "Karnataka (29)"}
        self.assertEqual((bill.check({**inv, "tax_kind": "cgst_sgst"})["ok"], bill.check({**inv, "tax_kind": "cgst_sgst"})["expected_tax_kind"]), (True, "cgst_sgst"))
        wrong = bill.check({**inv, "tax_kind": "igst"})
        self.assertEqual((wrong["ok"], wrong["tax_kind_ok"]), (False, False))
        other = bill.check({**inv, "place_of_supply": "Maharashtra (27)", "tax_kind": "igst"})
        self.assertEqual((other["ok"], other["expected_tax_kind"]), (True, "igst"))
        self.assertEqual(bill.check({**inv, "place_of_supply": "27", "tax_kind": "igst"})["ok"], True)
        with self.assertRaises(ValueError):
            bill.check({**inv, "vendor_gstin": "SHORT", "tax_kind": "igst"})
        self.assertNotIn("tax_kind_ok", bill.check({k: v for k, v in inv.items() if k != "place_of_supply"}))  # no state data: not checked

    def test_a_credit_note_is_not_checked_as_a_bill(self):
        with self.assertRaises(ValueError):
            bill.check({"subtotal": -1000, "tax_amount": -180, "total": -1180, "lines": [-1000]})

    def test_total_tolerance_boundary_and_an_inclusive_invoice_with_round_off(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [1000]}
        self.assertTrue(bill.check(inv, "1179.00")["ok"])
        self.assertFalse(bill.check(inv, "1178.99")["ok"])
        round_off = {"subtotal": 847.46, "tax_amount": 152.54, "total": 1000, "adjustment": 0.4, "lines": [999.6]}
        self.assertEqual(bill.check(round_off)["tax_mode"], "inclusive")

    def test_with_tds_the_app_bill_total_is_net_of_tds(self):
        inv = {"subtotal": 1000, "tax_amount": 180, "total": 1180, "lines": [1000], "tds_rate": 2}
        out = bill.check(inv, "1160.00")
        self.assertEqual((out["tds"], out["expected_bill_total"], out["difference"], out["ok"]), ("20.00", "1160.00", "0.00", True))
        self.assertFalse(bill.check(inv, "1180.00")["ok"])  # the gross total is not what the app shows
        with self.assertRaises(ValueError):
            bill.check({**inv, "tds_rate": 150})

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "i.json"
            f.write_text(json.dumps({"subtotal": 1, "tax_amount": 0, "total": 1, "lines": [1]}))
            self.assertEqual(bill.main(["check", "--invoice", str(f), "--bill-total", "1"]), 0)
            self.assertEqual(bill.main(["check", "--invoice", str(f), "--bill-total", "9"]), 1)
            self.assertEqual(bill.main(["check", "--invoice", str(Path(d) / "none.json")]), 2)


if __name__ == "__main__":
    unittest.main()
