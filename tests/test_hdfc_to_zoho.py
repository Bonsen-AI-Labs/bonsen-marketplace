"""Tests for skills/bank-to-zoho/scripts/hdfc_to_zoho.py on synthetic statements.

Every name, number and account here is made up. Never put a real statement in this repo.
Run: python3 -m unittest discover -s tests
"""

import contextlib
import csv
import io
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "bank-to-zoho" / "scripts"))
import hdfc_to_zoho as h  # noqa: E402

STARS = ["********"] * 7


def statement(txn_rows, opening, debits, credits, closing, dr, cr):
    return [
        ["HDFC BANK Ltd.  Page No .:   1  Statement of accounts", "", "", "", "", "", ""],
        ["M/S.  EXAMPLE TRADING LLP", "", "", "", "Account No :50100000001234   PB Customer", "", ""],
        ["Statement From  :  01/10/2026         To  :  31/10/2026", "", "", "", "", "", ""],
        ["*" * 40, "", "", "", "", "", ""],
        ["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"],
        STARS,
        *txn_rows,
        STARS,
        ["*" * 40, "", "", "", "", "", ""],
        ["", "", "", "", "", "", ""],
        ["STATEMENT SUMMARY  :-", "", "", "", "", "", ""],
        ["Opening Balance", "", "", "", "Debits", "Credits", "Closing Bal"],
        [opening, "", "", "", debits, credits, closing],
        ["", "", "", "", "", "", ""],
        ["", "", "", "", "Dr Count", "Cr Count", ""],
        ["", "", "", "", dr, cr, ""],
        ["Generated On:", "01-Nov-2026 10:00", "", "", "", "", ""],
        ["---  End Of Statement ---", "", "", "", "", "", ""],
    ]


GOOD = statement(
    [
        ["01/10/26", "UPI-ACME TRADERS-acme@okhdfc-HDFC0000001-123456789012-RENT", "0000123456789012", "01/10/26", 1500.5, "", 8499.5],
        ["03/10/26", "NEFT CR-ICIC0000002-GLOBEX PVT LTD-INVOICE 42", "ICICN52026100300", "03/10/26", "", "25,000.00", 33499.5],
        ["05/10/26", "IMPS-612345678901-JANE DOE-SBIN-XXXXXXX1234-SALARY", "0000612345678901", "05/10/26", 10000, "", 23499.5],
        ["07/10/26", "ME DC SI 416021XXXXXX1234 IND*EXAMPLESOFT (PGSI)", "0000000000000042", "07/10/26", 2177.96, "", 21321.54],
        ["09/10/26", "INTEREST PAID TILL 30-SEP-2026", "", "09/10/26", "", 12.46, 21334.0],
        ["", "CONTINUED NARRATION", "", "", "", "", ""],
    ],
    opening=10000.0, debits=13678.46, credits=25012.46, closing=21334.0, dr=3, cr=2,
)


def run(rows, *flags):
    """Run convert() on in-memory rows; return (ok, printed text, written CSV rows or None)."""
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "out" / "statement-zoho.csv"
        original, h.read_xls = h.read_xls, lambda _: rows
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                ok = h.convert(Path("statement.xls"), dst, "--details" in flags, "--skip-checks" in flags)
        finally:
            h.read_xls = original
        written = list(csv.reader(dst.open(encoding="utf-8"))) if dst.exists() else None
        return ok, out.getvalue(), written


class Convert(unittest.TestCase):
    def test_clean_statement_maps_to_zoho(self):
        ok, out, rows = run(GOOD)
        self.assertTrue(ok)
        self.assertIn("checks: all passed", out)
        self.assertIn("account ending 1234, period 2026-10-01 to 2026-10-31", out)
        self.assertIn("5 transactions (3 withdrawals, 2 deposits), 1 without a payee", out)
        self.assertEqual(rows[0], h.ZOHO_HEADER)
        self.assertEqual(
            rows[1],
            ["2026-10-01", "1500.50", "0", "ACME TRADERS",
             "UPI-ACME TRADERS-acme@okhdfc-HDFC0000001-123456789012-RENT", "0000123456789012"],
        )
        self.assertEqual(rows[2][:4], ["2026-10-03", "0", "25000.00", "GLOBEX PVT LTD"])
        self.assertEqual(rows[3][3], "JANE DOE")
        self.assertEqual(rows[4][3], "EXAMPLESOFT (PGSI)")
        self.assertEqual(rows[5][3], "")  # no rule matches: blank, not guessed
        self.assertEqual(rows[5][4], "INTEREST PAID TILL 30-SEP-2026 CONTINUED NARRATION")
        self.assertEqual(len(rows), 6)

    def test_mismatch_writes_nothing_and_prints_no_amounts(self):
        bad = [list(r) for r in GOOD]
        bad[6][4] = 1600.5  # first withdrawal off by 100
        ok, out, rows = run(bad)
        self.assertFalse(ok)
        self.assertIsNone(rows)
        self.assertIn("row 1: running balance", out)
        self.assertNotIn("row 2:", out)  # resynced after the bad row
        self.assertIn("total withdrawals does not match", out)
        for secret in ("1600.50", "8499.50", "13778.46", "ACME", "50100000001234"):
            self.assertNotIn(secret, out)

    def test_details_show_amounts(self):
        bad = [list(r) for r in GOOD]
        bad[6][4] = 1600.5
        _, out, _ = run(bad, "--details")
        self.assertIn("running balance 8399.50 but statement says 8499.50", out)

    def test_skip_checks_writes_anyway_and_still_fails(self):
        dropped = GOOD[:7] + GOOD[8:]  # lose the NEFT deposit
        ok, out, rows = run(dropped, "--skip-checks")
        self.assertFalse(ok)
        self.assertIn("deposit count does not match", out)
        self.assertEqual(len(rows), 5)

    def test_date_outside_period(self):
        late = [list(r) for r in GOOD]
        late[10][0] = "01/11/26"
        _, out, _ = run(late)
        self.assertIn("row 5: date outside the statement period", out)

    def test_money_has_no_float_drift(self):
        st = h.parse(GOOD)
        self.assertEqual(st.txns[0].withdrawal, Decimal("1500.50"))
        self.assertEqual(st.txns[1].deposit, Decimal("25000.00"))

    def test_not_a_statement(self):
        with self.assertRaisesRegex(ValueError, "HDFC account statement"):
            h.parse([["Name", "Amount"], ["x", 1]])


class Payee(unittest.TestCase):
    def test_rules(self):
        cases = {
            "RTGS DR-SBIN0000003-INITECH LTD-NETBANK, MUM-HDFCR52026": "INITECH LTD",
            "POS 416021XXXXXX1234 EXAMPLE MART": "EXAMPLE MART",
            "CHQ DEP - MICR 3 - BANGALORE": "",
        }
        for narration, want in cases.items():
            self.assertEqual(h.payee(narration), want, narration)


if __name__ == "__main__":
    unittest.main()
