"""Tests for engine/ap/request_key.py.

Run: python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine" / "ap"))
import request_key as rk  # noqa: E402

G = "29ABCDE1234F1Z5"


class RequestKeyTests(unittest.TestCase):
    def test_a_gstin_vendor_key_is_gstin_and_normalised_bill_number(self):
        self.assertEqual(rk.bill_key(G, None, "INV/2026 -- 17"), "29abcde1234f1z5-inv-2026-17")

    def test_same_input_same_key_and_different_bill_numbers_differ(self):
        self.assertEqual(rk.bill_key(G, None, "INV-1"), rk.bill_key(G, "ignored", "inv-1"))
        self.assertNotEqual(rk.bill_key(G, None, "INV-1"), rk.bill_key(G, None, "INV-2"))

    def test_a_vendor_without_a_gstin_uses_a_name_hash_so_long_names_never_collide(self):
        a = "Acme Industrial and Trading Company Private Limited"
        b = "Acme Industrial and Trading Company Private Limited Mumbai"
        ka, kb = rk.bill_key(None, a, "INV-1"), rk.bill_key(None, b, "INV-1")
        self.assertNotEqual(ka, kb)
        self.assertNotEqual(rk.bill_key(None, a, "INV-1"), rk.bill_key(None, a, "INV-2"))
        self.assertEqual(rk.bill_key(None, a, "INV-1"), rk.bill_key(None, "  ACME industrial, and trading company  PRIVATE limited ", "inv-1"))  # normalised name
        self.assertTrue(ka.startswith("n") and " " not in ka)

    def test_a_long_bill_number_is_cut_with_a_hash_of_the_whole_number(self):
        n1, n2 = "INVOICE-2026-27-NORTH-REGION-0000000001", "INVOICE-2026-27-NORTH-REGION-0000000002"
        k1, k2 = rk.bill_key(G, None, n1), rk.bill_key(G, None, n2)
        self.assertLessEqual(len(k1), rk.MAX)
        self.assertNotEqual(k1, k2)
        self.assertLessEqual(len(f"fo-{k1}"), 43)

    def test_bad_input_is_refused(self):
        for args in ((G, None, "---"), ("SHORT", None, "INV-1"), (None, None, "INV-1"), (None, "!!!", "INV-1")):
            with self.assertRaises(ValueError):
                rk.bill_key(*args)

    def test_cli_prints_every_key_and_exits_2_on_bad_input(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(rk.main(["--bill-number", "INV-1", "--gstin", G]), 0)
        got = json.loads(out.getvalue())
        self.assertEqual((got["vendor_key"], got["pdf_key"], got["reference_number"]), ("vendor-" + G.lower(), got["key"] + "-pdf", "fo-" + got["key"]))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(rk.main(["--bill-number", "INV-1"]), 2)


if __name__ == "__main__":
    unittest.main()
