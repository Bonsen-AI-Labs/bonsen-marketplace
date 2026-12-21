"""Tests for engine/ledger/journals.py. Every account and number here is made up."""

import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "ledger"))
import journals  # noqa: E402


def journal(ref="J-1", day="2026-11-30", lines=None):
    return {"date": day, "reference": ref, "narration": "Month-end entry",
            "lines": lines or [{"account": "Rent Expense", "debit": 1000.5, "credit": 0, "description": "November"},
                               {"account": "Accrued Expenses", "debit": 0, "credit": 1000.5}]}


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = journals.main([str(a) for a in argv])
    return code, json.loads(out.getvalue())


class Check(unittest.TestCase):
    def test_a_good_journal(self):
        out = journals.check({"journals": [journal()], "accounts": ["rent expense", "Accrued Expenses"], "period": "2026-11", "lock_date": "2026-10-31"})
        self.assertTrue(out["ok"])
        self.assertEqual((out["count"], out["total"]), (1, 1000.5))

    def test_every_problem_is_named(self):
        bad = [journal("J-1", lines=[{"account": "Rent Expense", "debit": 100}, {"account": "Cash", "credit": 90}]),
               journal("J-1"),
               journal("J-3", day="2026-10-15"),
               journal("J-4", lines=[{"account": "Rent Expense", "debit": 10, "credit": 10}, {"account": "", "debit": -5}, {"account": "Mystery", "credit": 1.005}]),
               journal("OLD-1"),
               journal("", day="soon", lines=[{"account": "Rent Expense", "debit": 1}])]
        out = journals.check({"journals": bad, "accounts": ["Rent Expense", "Accrued Expenses", "Cash"], "period": "2026-11",
                              "lock_date": "2026-10-31", "posted_references": ["OLD-1"]})
        self.assertFalse(out["ok"])
        self.assertEqual(out["with_problems"], 6)
        text = [" | ".join(j["problems"]) for j in out["journals"]]
        self.assertIn("does not balance: debit 100, credit 90", text[0])
        self.assertIn("used twice", text[1])
        self.assertIn("outside 2026-11", text[2])
        self.assertIn("locked period", text[2])
        for part in ("has a debit and a credit", "no account", "amount below 0", "not in the chart", "more than two decimals"):
            self.assertIn(part, text[3])
        self.assertIn("already in the books", text[4])
        for part in ("no reference", "no valid date", "fewer than two lines"):
            self.assertIn(part, text[5])


class Files(unittest.TestCase):
    def test_csv_with_the_apps_column_names_and_date_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "in.json", Path(tmp) / "j.csv"
            src.write_text(json.dumps({"journals": [journal()], "columns": {"reference": "Ref No"}, "date_format": "%d/%m/%Y"}))
            code, out = run("csv", "--in", src, "--csv", dst)
            self.assertEqual((code, out["rows_written"]), (0, 2))
            with dst.open() as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows[0], ["Ref No", "Journal Date", "Notes", "Account", "Debit", "Credit", "Description"])
            self.assertEqual(rows[1], ["J-1", "30/11/2026", "Month-end entry", "Rent Expense", "1000.50", "", "November"])
            self.assertEqual(rows[2][4:6], ["", "1000.50"])

    def test_no_file_when_a_journal_is_wrong(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "in.json", Path(tmp) / "j.csv"
            src.write_text(json.dumps({"journals": [journal(lines=[{"account": "A", "debit": 5}, {"account": "B", "credit": 4}])]}))
            code, out = run("csv", "--in", src, "--csv", dst)
            self.assertEqual(code, 1)
            self.assertFalse(dst.exists())
            self.assertIn("no file written", out["error"])

    def test_reverse_swaps_the_sides(self):
        out = journals.reverse({"journals": [journal()], "reverse_on": "2026-12-01"})["journals"][0]
        self.assertEqual((out["date"], out["reference"], out["reverses"]), ("2026-12-01", "J-1-REV", "J-1"))
        self.assertEqual([(x["account"], x["debit"], x["credit"]) for x in out["lines"]], [("Rent Expense", 0, 1000.5), ("Accrued Expenses", 1000.5, 0)])
        self.assertTrue(journals.check({"journals": [out]})["ok"])
        self.assertEqual(journals.reverse({"journals": [journal()]})["journals"][0]["date"], "2026-12-01")


if __name__ == "__main__":
    unittest.main()
