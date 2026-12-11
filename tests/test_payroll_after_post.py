"""Payslips and the salary tax of the deposit read the payroll that was posted, as `check --save`
writes it from the approval log, for the month asked. Runs the steps of
skills/payroll/references/payslips.md and skills/tax-compliance/references/tds.md (step 6).
Every name and number here is made up.

Run: python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
for part in ("state", "payroll", "ledger", "tax"):
    sys.path.insert(0, str(ROOT / "engine" / part))
import finance_state as fs  # noqa: E402
import payroll  # noqa: E402
import tds  # noqa: E402
from test_payroll_post_flow import KEY, MONTH, FakeBooks, post_payroll  # noqa: E402

FLAT_10 = {"year_start_month": 4, "standard_deduction": 0, "cess_percent": 0, "slabs": [{"up_to": None, "rate": 10}]}


def call(module, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = module.main([str(a) for a in argv])
    return code, json.loads(out.getvalue())


class AfterThePost(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.entity = Path(self.tmp.name) / ".finance" / "example-trading"
        self.m = self.entity / MONTH
        (self.m / "payroll").mkdir(parents=True)
        self.posted = self.m / "payroll" / "posted.json"
        self.result = self.m / "payroll" / "result.json"
        self.ids = ("--month-dir", self.m, "--proposal", "payroll-1", "--item", KEY)

    def run_payroll(self, a, b):
        src = self.m / "payroll" / "input.json"
        src.write_text(json.dumps({
            "month": MONTH, "tax_table": FLAT_10, "policy": {"leave": {"day_rate": {"basis": "fixed", "days": 30}}, "tax": {"method": "remaining_months"}},
            "employees": [{"id": "A", "name": "Emp A", "monthly_gross": a}, {"id": "B", "name": "Emp B", "monthly_gross": b}],
            "inputs": {"A": {"unpaid_leave_days": 0}, "B": {"unpaid_leave_days": 0}}}))
        return call(payroll, "run", "--in", src, "--out", self.result)[1]

    def save_posted(self):
        """payslips.md step 0 and tds.md step 6: the posted payroll, written from the approval log."""
        return call(fs, "check", *self.ids, "--save", self.posted)[1]

    def ask(self, command, *more, month=MONTH):
        return call(payroll, command, "--in", self.posted, "--month", month, *more)

    def gross(self, out):
        return {x["emp_id"]: (x["monthly_gross"], x["tax"], x["payment"]["amount"]) for x in out["payslips"]}

    def test_check_save_rewrites_the_posted_payroll_from_the_log(self):
        first = self.run_payroll(1200, 800)
        self.assertEqual(post_payroll(FakeBooks(), self.entity, [x["account"] for x in first["journal"]["lines"]]), "posted: J-1")
        self.run_payroll(2300, 1700)                                      # a changed draft after the post
        self.posted.write_text(json.dumps(json.loads(self.result.read_text())["posting"]))   # a stale or hand-made copy
        self.assertEqual(self.save_posted()["saved"], str(self.posted))
        self.assertEqual(self.gross(self.ask("payslips")[1]), {"A": (1200, 120, 1080), "B": (800, 80, 720)})
        self.assertEqual(self.ask("withheld")[1]["tax_withheld"], 200)
        dep = tds.deposit({"table": {"deposit": {"day_next_month": 7}}, "month": MONTH, "lines": [],
                           "salary": {"code": "S1", "tax": self.ask("withheld")[1]["tax_withheld"]}, "books_payable": 200})
        self.assertEqual((dep["total"], dep["agrees_with_books"], dep["final"]), (200, True, True))

    def test_the_posted_payroll_is_for_the_month_asked(self):
        first = self.run_payroll(1200, 800)
        post_payroll(FakeBooks(), self.entity, [x["account"] for x in first["journal"]["lines"]])
        for command in ("payslips", "withheld"):
            code, out = self.ask(command, month="2026-11")
            self.assertEqual(code, 1)
            self.assertIn("payroll of 2026-10, not 2026-11", out["error"])
            self.assertEqual(call(payroll, command, "--in", self.posted)[0], 1)    # no month: refused
        self.assertEqual(call(payroll, "withheld", "--in", self.result, "--month", MONTH)[0], 1)   # a run result is not the posting

    def test_no_posted_payroll_saves_nothing(self):
        self.run_payroll(1200, 800)
        self.assertEqual(self.save_posted()["reason"], "proposal_not_found")
        p = self.m / "proposals" / "payroll-1.json"                       # approved, not written yet
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"id": "payroll-1", "target": {"toolkit": "books_app"},
                                 "items": [{"key": KEY, "action": "create_journal", "payload": json.loads(self.result.read_text())["posting"]}]}))
        call(fs, "approve", *self.ids[:4], "--approver", "A Reviewer")
        self.assertTrue(call(fs, "check", *self.ids, "--toolkit", "books_app", "--save", self.posted)[1]["ok"])
        self.assertFalse(self.posted.exists())
        p.write_text(p.read_text().replace('"books_app"', '"other_app"'))   # changed after the yes: never saved
        self.assertEqual(self.save_posted()["reason"], "changed_after_approval")
        self.assertFalse(self.posted.exists())

    def legacy(self, payload):
        """A proposal approved before the posting held the pay sheet, written to the books."""
        p = self.m / "proposals" / "payroll-1.json"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"id": "payroll-1", "target": {"toolkit": "books_app"},
                                 "items": [{"key": KEY, "action": "create_journal", "payload": payload}]}))
        call(fs, "approve", *self.ids[:4], "--approver", "A Reviewer")
        call(fs, "step", *self.ids, "--step", "started")
        call(fs, "executed", *self.ids, "--result", "ok", "--ref", "J-1")
        self.assertEqual(self.save_posted()["saved"], str(self.posted))

    def test_an_older_posting_without_rows(self):
        first = self.run_payroll(1200, 800)
        self.legacy({k: first["posting"][k] for k in ("month", "journal", "payments", "month_entry")})
        self.assertEqual(self.ask("withheld")[1]["tax_withheld"], 200)     # the approved history line holds the tax
        self.assertIn("--result", self.ask("payslips")[1]["error"])
        self.run_payroll(800, 1200)                                        # the same journal pays other people
        self.assertIn("not the payroll that was posted", self.ask("payslips", "--result", self.result, "--confirmed")[1]["error"])
        self.run_payroll(1200, 800)
        code, out = self.ask("payslips", "--result", self.result)
        self.assertEqual(code, 1)
        self.assertIn('"ytd"', out["error"])
        code, out = self.ask("payslips", "--result", self.result, "--confirmed")
        self.assertEqual((code, self.gross(out)), (0, {"A": (1200, 120, 1080), "B": (800, 80, 720)}))

    def test_an_older_posting_of_the_journal_alone(self):
        first = self.run_payroll(1200, 800)
        self.legacy(first["journal"])
        self.assertIn("--result", self.ask("withheld")[1]["error"])
        self.run_payroll(2300, 1700)                                       # other tax, so another journal
        self.assertEqual(self.ask("withheld", "--result", self.result, "--confirmed")[0], 1)
        self.run_payroll(1200, 800)
        self.assertEqual(self.ask("withheld", "--result", self.result)[0], 1)
        self.assertEqual(self.ask("withheld", "--result", self.result, "--confirmed")[1]["tax_withheld"], 200)
        self.assertEqual(self.ask("payslips", "--result", self.result)[0], 1)
        self.assertEqual(self.gross(self.ask("payslips", "--result", self.result, "--confirmed")[1]), {"A": (1200, 120, 1080), "B": (800, 80, 720)})


if __name__ == "__main__":
    unittest.main()
