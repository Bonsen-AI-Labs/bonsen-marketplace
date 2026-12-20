"""Tests for engine/bank/proof.py on made-up balances.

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
import proof as pf  # noqa: E402

BASE = {
    "statement_opening": "1000.00", "statement_closing": "1450.00", "books_balance": "1200.00",
    "lines": [{"amount": 800, "direction": "in"}, {"amount": 350, "direction": "out"}],
    "open_items": [
        {"id": "dep", "type": "deposit_in_transit", "amount": 100},
        {"id": "chq", "type": "outstanding_payment", "amount": 400},
        {"id": "int", "type": "credit_not_booked", "amount": 5},
        {"id": "fee", "type": "charge_not_booked", "amount": 55},
    ],
}


class ProofTests(unittest.TestCase):
    def test_balanced_month_proves(self):
        out = pf.prove(BASE)
        self.assertEqual((out["adjusted_bank"], out["adjusted_books"], out["difference"], out["ok"]), ("1150.00", "1150.00", "0.00", True))
        self.assertEqual(out["statement"]["expected_closing"], "1450.00")

    def test_signed_errors_adjust_their_own_side(self):
        data = {**BASE, "open_items": BASE["open_items"] + [{"id": "e1", "type": "bank_error", "amount": "-10"}, {"id": "e2", "type": "book_error", "amount": "-10"}]}
        self.assertTrue(pf.prove(data)["ok"])

    def test_a_difference_is_not_ok_and_exits_1(self):
        data = {**BASE, "books_balance": "1200.01"}
        out = pf.prove(data)
        self.assertEqual((out["difference"], out["ok"]), ("-0.01", False))
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "p.json"
            f.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(pf.main([str(f)]), 1)
            f.write_text(json.dumps(BASE), encoding="utf-8")
            self.assertEqual(pf.main([str(f)]), 0)

    def test_lines_that_do_not_reach_the_closing_balance_fail_even_when_adjusted_balances_agree(self):
        out = pf.prove({**BASE, "lines": [{"amount": 800, "direction": "in"}]})
        self.assertEqual((out["statement"]["difference"], out["difference"], out["ok"]), ("-350.00", "0.00", False))

    def test_bad_input_exits_2(self):
        for bad in ({**BASE, "open_items": [{"type": "guess", "amount": 1}]}, {**BASE, "open_items": [{"type": "outstanding_payment", "amount": -1}]},
                    {**BASE, "statement_closing": None}, {**BASE, "lines": [{"amount": 1, "direction": "up"}]}):
            with self.assertRaises(ValueError):
                pf.prove(bad)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "p.json"
            f.write_text("[]", encoding="utf-8")
            self.assertEqual(pf.main([str(f)]), 2)


if __name__ == "__main__":
    unittest.main()
