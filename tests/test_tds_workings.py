"""Tests for engine/tds/workings.py on made-up deductions.

Run: python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine" / "tds"))
import workings as tw  # noqa: E402

COMPANY_PAN, PERSON_PAN = "AAACA1234A", "AAAPA1234A"


def bill(section, rate, base, tds, pan=COMPANY_PAN, vendor="Acme"):
    return {"vendor": vendor, "pan": pan, "section": section, "rate": rate, "base": base, "tds": tds, "date": "2030-05-10"}


class TdsWorkingsTests(unittest.TestCase):
    def test_totals_per_section_and_challans_by_deductee_type(self):
        out = tw.workings({"month": "2030-05", "bills": [
            bill("194J(b)", 10, 50000, 5000), bill("194 j (b)", 10, 20000, 2000, pan=PERSON_PAN, vendor="A Consultant"),
            bill("194C", 2, 10000, 200)],
            "other": [{"section": "192", "tds": 15000, "deductee": "employees"}]})
        self.assertEqual(out["sections"], [
            {"section": "192", "count": 1, "base": "0.00", "tds": "15000.00"},
            {"section": "194C", "count": 1, "base": "10000.00", "tds": "200.00"},
            {"section": "194J(b)", "count": 2, "base": "70000.00", "tds": "7000.00"}])
        self.assertEqual([(c["section"], c["deductee_type"], c["tds"]) for c in out["challans"]],
                         [("192", "non_company", "15000.00"), ("194C", "company", "200.00"), ("194J(b)", "company", "5000.00"), ("194J(b)", "non_company", "2000.00")])
        self.assertEqual({c["due_date"] for c in out["challans"]}, {"2030-06-07"})
        self.assertEqual((out["total_tds"], out["checks"]), ("22200.00", []))

    def test_due_dates_for_march_and_december(self):
        self.assertEqual(tw.workings({"month": "2031-03", "bills": [bill("194H", 2, 100, 2)]})["challans"][0]["due_date"], "2031-04-30")
        self.assertEqual(tw.workings({"month": "2030-12", "bills": [bill("194H", 2, 100, 2)]})["challans"][0]["due_date"], "2031-01-07")

    def test_checks_flag_but_never_fail(self):
        out = tw.workings({"month": "2030-05", "bills": [
            bill("194H", 5, 1000, 50),                     # 194H is 2% since October 2024
            bill("194C", 2, 1000, 20, pan=PERSON_PAN),     # an individual under 194C is 1%
            bill("194J(a)", 2, 1000, 30),                  # 2% of 1000 is 20, not 30
            bill("194Q", 0.1, 100000, 100, pan=""),        # no PAN
            bill("194ZZ", 1, 100, 1)]})                    # no standard rate here
        issues = [(c["section"], c["issue"]) for c in out["checks"]]
        self.assertEqual(issues, [("194H", "rate_mismatch"), ("194C", "rate_mismatch"), ("194J(a)", "amount_mismatch"), ("194Q", "no_pan"), ("194ZZ", "unknown_section")])
        self.assertIn(("194Q", "unknown"), [(c["section"], c["deductee_type"]) for c in out["challans"]])

    def test_194c_without_pan_accepts_either_rate(self):
        out = tw.workings({"month": "2030-05", "bills": [bill("194C", 1, 1000, 10, pan=None), bill("194C", 2, 1000, 20, pan=None)]})
        self.assertEqual([c["issue"] for c in out["checks"]], ["no_pan", "no_pan"])

    def test_bad_input_exits_2(self):
        for bad in ({"month": "2030-5"}, {"month": "2030-05", "bills": [bill("194C", 2, -1, 0)]}, {"month": "2030-05", "bills": [bill("", 2, 1, 0)]}, []):
            with self.assertRaises(ValueError):
                tw.workings(bad)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "t.json"
            f.write_text(json.dumps({"month": "bad"}), encoding="utf-8")
            self.assertEqual(tw.main([str(f)]), 2)


if __name__ == "__main__":
    unittest.main()
