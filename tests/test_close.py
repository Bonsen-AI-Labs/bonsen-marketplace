"""Tests for engine/close/close.py. Every task, rule and date here is made up."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "close"))
import close  # noqa: E402

TEMPLATE = {"phases": ["collect", "record", "report", "lock"], "lock_task": "close.lock", "tasks": [
    {"key": "bills.extract", "name": "Extract bills", "phase": "collect"},
    {"key": "bills.gather", "name": "Gather bills", "phase": "collect", "required": False},
    {"key": "bank.reconcile", "name": "Reconcile", "phase": "record", "after": ["bills.extract"]},
    {"key": "pay.run", "name": "Payroll", "phase": "record", "needs": "payroll"},
    {"key": "report.statements", "name": "Statements", "phase": "report", "after": ["bank.reconcile", "pay.run"]},
    {"key": "close.lock", "name": "Lock", "phase": "lock", "after": ["report.statements"]}]}


def task(status, note=""):
    return {"status": status, "note": note, "updated_at": "2026-12-01T00:00:00Z"}


def checklist(tasks, **more):
    return close.checklist({"template": TEMPLATE, "close": {"schema": 1, "month": "2026-11", "tasks": tasks}, **more})


class Checklist(unittest.TestCase):
    def test_a_new_month(self):
        out = checklist({})
        self.assertEqual([t["key"] for t in out["tasks"]], ["bills.extract", "bills.gather", "bank.reconcile", "report.statements", "close.lock"])   # no payroll
        self.assertEqual(out["next"], ["bills.extract", "bills.gather"])
        self.assertEqual((out["done"], out["of"], out["ready_to_lock"]), (0, 3, False))

    def test_parts_of_a_task_must_all_be_done(self):
        out = checklist({"bills.extract": task("done"), "bank.reconcile.acct-1": task("done", "agrees"), "bank.reconcile.acct-2": task("blocked", "statement missing")})
        row = {t["key"]: t for t in out["tasks"]}["bank.reconcile"]
        self.assertEqual((row["status"], row["note"]), ("blocked", "acct-1: agrees; acct-2: statement missing"))
        self.assertEqual(out["blocked"], [{"key": "bank.reconcile", "note": "acct-1: agrees; acct-2: statement missing"}])
        self.assertEqual({t["key"]: t for t in out["tasks"]}["report.statements"]["waits_for"], ["bank.reconcile"])

    def test_ready_to_lock_then_locked(self):
        done = {"bills.extract": task("done"), "bank.reconcile.a": task("done"), "report.statements": task("done")}
        out = checklist(done)
        self.assertTrue(out["ready_to_lock"])                       # gather is not required
        self.assertEqual(out["blocks_lock"], [])
        self.assertFalse(out["locked"])
        self.assertTrue(checklist({**done, "close.lock": task("done")})["locked"])

    def test_registrations_skip_extra_and_approval(self):
        out = checklist({"pay.run": task("pending_approval", "5 payslips"), "odd.task": task("done")}, registrations=["payroll"], skip=["bills.gather"],
                        extra=[{"key": "close.custom.rent", "name": "Rent review", "phase": "report"}])
        keys = [t["key"] for t in out["tasks"]]
        self.assertIn("pay.run", keys)
        self.assertNotIn("bills.gather", keys)
        self.assertIn("close.custom.rent", keys)
        self.assertEqual(out["waiting_for_approval"], ["pay.run"])
        self.assertEqual(out["not_in_template"], ["odd.task"])
        self.assertNotIn("pay.run", out["next"])

    def test_shipped_template_is_consistent(self):
        template = json.loads((ROOT / "engine" / "close" / "close_checklist.json").read_text())
        keys = [t["key"] for t in template["tasks"]]
        self.assertEqual(len(keys), len(set(keys)))
        for t in template["tasks"]:
            self.assertIn(t["phase"], template["phases"], t["key"])
            for a in t.get("after", []):
                self.assertIn(a, keys, t["key"])
                self.assertLess(keys.index(a), keys.index(t["key"]), t["key"])
            self.assertRegex(t["key"], r"^[a-z0-9-]+(\.[A-Za-z0-9_-]+)+$")
        self.assertIn(template["lock_task"], keys)
        out = close.checklist({"template": template, "close": {}, "registrations": ["tds", "gst", "payroll", "sales", "claims"]})
        self.assertEqual(len(out["tasks"]), len(keys))


PACK = {"year_start_month": 4, "as_of": "2026-01-01", "rules": [
    {"key": "withheld", "name": "Deposit tax withheld", "needs": "tds", "frequency": "monthly", "day": 7, "exceptions": {"3": "04-30"}},
    {"key": "statement", "name": "Quarterly statement", "needs": "tds", "frequency": "quarterly", "day": 31, "months_after": 1, "exceptions": {"Q4": "05-31"}},
    {"key": "instalment", "name": "Advance tax", "needs": "advance_tax", "frequency": "dates", "dates": ["06-15", "12-15"]},
    {"key": "small", "name": "Small filers pay", "needs": "quarterly", "frequency": "monthly", "day": 25, "skip_quarter_end": True},
    {"key": "payroll_dues", "name": "Payroll dues", "needs": "pf", "frequency": "monthly", "day": 15}]}


def calendar(**more):
    return close.calendar({"pack": PACK, "registrations": ["tds", "advance_tax"], "from": "2026-12-01", "to": "2027-05-31", "as_of": "2026-12-09", **more})


class Calendar(unittest.TestCase):
    def test_dates_and_exceptions(self):
        out = calendar()
        got = [(r["due"], r["key"], r["period"]) for r in out["rows"]]
        self.assertEqual(got, [("2026-12-07", "withheld", "2026-11"), ("2026-12-15", "instalment", "2026"), ("2027-01-07", "withheld", "2026-12"),
                               ("2027-01-31", "statement", "2026-Q3"), ("2027-02-07", "withheld", "2027-01"), ("2027-03-07", "withheld", "2027-02"),
                               ("2027-04-30", "withheld", "2027-03"), ("2027-05-07", "withheld", "2027-04"), ("2027-05-31", "statement", "2026-Q4")])

    def test_status(self):
        out = calendar()
        self.assertEqual([r["status"] for r in out["rows"]][:3], ["overdue", "due_soon", "upcoming"])
        self.assertEqual(out["overdue"], ["withheld:2026-11"])
        out = calendar(done=["withheld:2026-11"])
        self.assertEqual((out["rows"][0]["status"], out["overdue"]), ("done", []))

    def test_quarter_end_is_skipped_and_day_is_clamped(self):
        out = close.calendar({"pack": PACK, "registrations": ["quarterly", "tds"], "from": "2026-05-01", "to": "2026-08-31"})
        self.assertEqual([(r["due"], r["period"]) for r in out["rows"] if r["key"] == "small"], [("2026-05-25", "2026-04"), ("2026-06-25", "2026-05"), ("2026-08-25", "2026-07")])
        self.assertEqual([(r["due"], r["period"]) for r in out["rows"] if r["key"] == "statement"], [("2026-05-31", "2025-Q4"), ("2026-07-31", "2026-Q1")])

    def test_overrides_and_extra(self):
        out = calendar(registrations=["pf"], overrides={"payroll_dues": {"day": 20}}, extra=[{"key": "board", "name": "Board meeting", "due": "2026-12-18"}], to="2026-12-31")
        self.assertEqual([(r["due"], r["key"]) for r in out["rows"]], [("2026-12-18", "board"), ("2026-12-20", "payroll_dues")])

    def test_shipped_pack_runs(self):
        pack = json.loads((ROOT / "engine" / "packs" / "in" / "in_calendar.json").read_text())
        needs = sorted({r["needs"] for r in pack["rules"]})
        out = close.calendar({"pack": pack, "registrations": needs, "from": "2026-04-01", "to": "2027-03-31"})
        keys = {r["key"] for r in out["rows"]}
        self.assertEqual(keys, {r["key"] for r in pack["rules"]})
        monthly = [r for r in out["rows"] if r["key"] == "tds_deposit"]
        self.assertEqual(len(monthly), 12)
        self.assertEqual(monthly[0]["due"], "2026-04-30")           # the deposit for March has its own date
        self.assertTrue(pack["as_of"] and pack["note"])


if __name__ == "__main__":
    unittest.main()
