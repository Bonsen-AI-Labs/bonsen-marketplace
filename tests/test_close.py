"""Tests for engine/close/close.py. Every task, rule and date here is made up."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "close"))
import close  # noqa: E402

sys.path.insert(0, str(ROOT / "engine" / "state"))
import finance_state  # noqa: E402

TEMPLATE = {"phases": ["collect", "record", "report", "lock"], "lock_task": "close.lock", "tasks": [
    {"key": "bills.extract", "name": "Extract bills", "phase": "collect"},
    {"key": "bills.gather", "name": "Gather bills", "phase": "collect", "required": False},
    {"key": "bank.reconcile", "name": "Reconcile", "phase": "record", "after": ["bills.extract"]},
    {"key": "pay.run", "name": "Payroll", "phase": "record", "needs": "payroll"},
    {"key": "report.statements", "name": "Statements", "phase": "report", "after": ["bank.reconcile", "pay.run"]},
    {"key": "close.lock", "name": "Lock", "phase": "lock", "after": ["report.statements"]}]}


def cli(module, command, data, *more):
    """Run a script the way a skill does: a JSON file in, the printed JSON back."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.json"
        src.write_text(json.dumps(data))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = module.main([command, "--in", str(src), *[str(m) for m in more]])
    return code, json.loads(out.getvalue())


SHIPPED = json.loads((ROOT / "engine" / "close" / "close_checklist.json").read_text())
SHIPPED_PACK = json.loads((ROOT / "engine" / "packs" / "in" / "in_calendar.json").read_text())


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
        out = close.checklist({"template": template, "close": {}, "registrations": ["tds", "gst", "payroll", "sales", "claims"], "parts": {"bank_accounts": ["1111"]}})
        self.assertEqual(len(out["tasks"]), len(keys))

    def shipped_month(self, accounts_done):
        """Every task of the shipped template done, with the bank tasks recorded for the given accounts only."""
        per = [t["key"] for t in SHIPPED["tasks"] if t.get("per")]
        tasks = {t["key"]: task("done") for t in SHIPPED["tasks"] if t["key"] != SHIPPED["lock_task"] and t["key"] not in per}
        tasks.update({f"{k}.{a}": task("done") for k in per for a in accounts_done})
        return {"template": SHIPPED, "close": {"schema": 1, "month": "2026-11", "tasks": tasks}, "registrations": ["tds", "gst_monthly", "payroll", "sales", "claims"]}

    def test_every_expected_bank_account_is_needed(self):
        data = self.shipped_month(["1111"])
        code, out = cli(close, "checklist", {**data, "parts": {"bank_accounts": ["1111", "2222"]}})
        rows = {t["key"]: t for t in out["tasks"]}
        self.assertEqual((code, out["ready_to_lock"]), (0, False))
        self.assertEqual(out["blocks_lock"], ["bank-and-recon.convert", "bank-and-recon.reconcile"])
        self.assertEqual((rows["bank-and-recon.reconcile"]["status"], rows["bank-and-recon.reconcile"]["missing_parts"]), ("in_progress", ["2222"]))
        self.assertIn("not recorded yet: 2222", rows["bank-and-recon.reconcile"]["note"])
        # The adjusting entries wait for the reconciliation of every account, not of the first one.
        self.assertEqual(rows["close-month.adjust"]["waits_for"], ["bank-and-recon.reconcile"])
        code, out = cli(close, "checklist", {**self.shipped_month(["1111", "2222"]), "parts": {"bank_accounts": ["1111", "2222"]}})
        self.assertEqual((out["ready_to_lock"], out["blocks_lock"]), (True, []))
        # Without the list of accounts the script cannot know what is missing, so it refuses.
        code, out = cli(close, "checklist", data)
        self.assertEqual((code, out["ok"]), (1, False))
        self.assertIn("parts.bank_accounts", out["error"])

    def test_one_registration_model_for_the_tasks_and_the_dates(self):
        window = {"pack": SHIPPED_PACK, "from": "2026-12-01", "to": "2027-01-31"}
        for registrations, dates, not_dates in ((["tds", "gst_monthly"], {"gst_outward", "gst_summary"}, {"gst_outward_quarterly"}),
                                                (["tds", "gst_quarterly"], {"gst_outward_quarterly", "gst_summary_quarterly", "gst_quarterly_payment"}, {"gst_summary"})):
            with self.subTest(registrations=registrations):
                data = {"template": SHIPPED, "close": {}, "registrations": registrations, "parts": {"bank_accounts": []}}
                _, tracker = cli(close, "checklist", data)
                keys = {t["key"] for t in tracker["tasks"]}
                self.assertTrue({"tax-compliance.gst-match", "tax-compliance.gst-returns"} <= keys)
                self.assertFalse(tracker["ready_to_lock"])
                self.assertIn("tax-compliance.gst-returns", tracker["blocks_lock"])
                code, cal = cli(close, "calendar", {**window, "registrations": registrations})
                got = {r["key"] for r in cal["rows"]}
                self.assertEqual(code, 0)
                self.assertTrue(dates <= got, got)
                self.assertFalse(not_dates & got)
        # `gst` with no frequency: the tasks are there, and the calendar refuses to leave the dates out without a word.
        _, tracker = cli(close, "checklist", {"template": SHIPPED, "close": {}, "registrations": ["gst"], "parts": {"bank_accounts": []}})
        self.assertIn("tax-compliance.gst-returns", {t["key"] for t in tracker["tasks"]})
        code, cal = cli(close, "calendar", {**window, "registrations": ["gst"]})
        self.assertEqual(code, 1)
        self.assertIn("gst_monthly, gst_quarterly", cal["error"])


class BankAccountParts(unittest.TestCase):
    """Two accounts with the same last four digits are two accounts, through the commands the skills run."""

    TWO = [{"id": "acct-a", "ending": "1234"}, {"id": "acct-b", "ending": "1234"}]

    def month(self, tmp, *records):
        """Record bank tasks as /bank-and-recon does (finance_state.py status), and return close.json."""
        m = Path(tmp) / "example-co" / "2026-11"
        m.mkdir(parents=True)
        for key in records:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = finance_state.main(["status", "--month-dir", str(m), "--task", key, "--status", "done", "--at", "2026-12-01T00:00:00Z"])
            self.assertEqual(code, 0, out.getvalue())
        return json.loads((m / "close.json").read_text())

    def shipped(self, close_json, accounts):
        per = [t["key"] for t in SHIPPED["tasks"] if t.get("per")]
        tasks = {t["key"]: task("done") for t in SHIPPED["tasks"] if t["key"] != SHIPPED["lock_task"] and t["key"] not in per}
        tasks.update(close_json["tasks"])
        return cli(close, "checklist", {"template": SHIPPED, "close": {**close_json, "tasks": tasks},
                                         "registrations": ["tds", "gst_monthly", "payroll", "sales", "claims"], "parts": {"bank_accounts": accounts}})

    def test_a_done_account_keeps_its_twin_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorded = self.month(tmp, "bank-and-recon.convert.acct-a", "bank-and-recon.reconcile.acct-a")
            code, out = self.shipped(recorded, self.TWO)
            rows = {t["key"]: t for t in out["tasks"]}
            self.assertEqual((code, out["ready_to_lock"]), (0, False))
            for key in ("bank-and-recon.convert", "bank-and-recon.reconcile"):
                self.assertEqual((rows[key]["status"], rows[key]["missing_parts"]), ("in_progress", ["acct-b"]))
        with tempfile.TemporaryDirectory() as tmp:
            recorded = self.month(tmp, *(f"bank-and-recon.{m}.{a}" for m in ("convert", "reconcile") for a in ("acct-a", "acct-b")))
            self.assertEqual(self.shipped(recorded, self.TWO)[1]["ready_to_lock"], True)

    def test_an_account_listed_twice_is_refused(self):
        for accounts in (["1234", "1234"], self.TWO + [{"id": "acct-a", "ending": "9999"}], [{"id": "bad id"}]):
            with self.subTest(accounts=accounts):
                code, out = self.shipped({"schema": 1, "month": "2026-11", "tasks": {}}, accounts)
                self.assertEqual((code, out["ok"]), (1, False))
        with self.assertRaises(close.BadInput):
            close.checklist({"template": SHIPPED, "close": {}, "registrations": [], "parts": {"bank_accounts": ["1234", "1234"]}})

    def test_a_record_by_ending_only_counts_only_when_it_is_not_shared(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorded = self.month(tmp, "bank-and-recon.convert.1234", "bank-and-recon.reconcile.1234")
            # One account with that ending: the old record is that account's.
            _, out = self.shipped(recorded, [{"id": "acct-a", "ending": "1234"}, {"id": "acct-c", "ending": "5678"}])
            rows = {t["key"]: t for t in out["tasks"]}
            self.assertEqual((rows["bank-and-recon.reconcile"]["missing_parts"], rows["bank-and-recon.reconcile"]["ambiguous_records"]), (["acct-c"], []))
            # Two accounts share it: the old record stands for neither, and is shown to be recorded again.
            _, out = self.shipped(recorded, self.TWO)
            rows = {t["key"]: t for t in out["tasks"]}
            self.assertFalse(out["ready_to_lock"])
            self.assertEqual(rows["bank-and-recon.reconcile"]["missing_parts"], ["acct-a", "acct-b"])
            self.assertEqual(rows["bank-and-recon.reconcile"]["ambiguous_records"], ["bank-and-recon.reconcile.1234"])
            self.assertIn("record each account again by its id", rows["bank-and-recon.reconcile"]["note"])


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
        self.assertEqual(got, [("2026-12-07", "withheld", "2026-11"), ("2026-12-15", "instalment", "2026-12-15"), ("2027-01-07", "withheld", "2026-12"),
                               ("2027-01-31", "statement", "2026-Q3"), ("2027-02-07", "withheld", "2027-01"), ("2027-03-07", "withheld", "2027-02"),
                               ("2027-04-30", "withheld", "2027-03"), ("2027-05-07", "withheld", "2027-04"), ("2027-05-31", "statement", "2026-Q4")])

    def test_status(self):
        out = calendar()
        self.assertEqual([r["status"] for r in out["rows"]][:3], ["overdue", "due_soon", "upcoming"])
        self.assertEqual(out["overdue"], ["withheld:2026-11"])
        out = calendar(done=["withheld:2026-11"])
        self.assertEqual((out["rows"][0]["status"], out["overdue"]), ("done", []))

    def test_each_instalment_is_marked_done_on_its_own(self):
        data = {"pack": SHIPPED_PACK, "registrations": ["advance_tax"], "from": "2026-04-01", "to": "2027-03-31", "as_of": "2026-12-20"}
        _, out = cli(close, "calendar", data)
        june = next(r for r in out["rows"] if r["due"] == "2026-06-15")
        self.assertEqual(june["done_key"], "advance_tax:2026-06-15")
        self.assertEqual(len({r["done_key"] for r in out["rows"]}), 4)
        _, out = cli(close, "calendar", {**data, "done": [june["done_key"]]})      # the user paid June, and only June
        self.assertEqual([(r["due"], r["status"]) for r in out["rows"]],
                         [("2026-06-15", "done"), ("2026-09-15", "overdue"), ("2026-12-15", "overdue"), ("2027-03-15", "upcoming")])
        self.assertEqual(out["overdue"], ["advance_tax:2026-09-15", "advance_tax:2026-12-15"])
        # A rule with one date a year keeps the year as its period.
        _, out = cli(close, "calendar", {**data, "registrations": ["llp"]})
        self.assertEqual(sorted(r["done_key"] for r in out["rows"]), ["llp_accounts:2026", "llp_annual_return:2026"])

    def test_a_completion_saved_for_the_whole_year_marks_nothing_and_is_shown(self):
        data = {"pack": SHIPPED_PACK, "registrations": ["advance_tax"], "from": "2026-04-01", "to": "2027-03-31", "as_of": "2026-12-20",
                "done": ["advance_tax:2026"]}
        code, out = cli(close, "calendar", data)
        self.assertEqual(code, 0)
        self.assertEqual([r["status"] for r in out["rows"]], ["overdue", "overdue", "overdue", "upcoming"])
        [entry] = out["ambiguous_done"]
        self.assertEqual(entry["done"], "advance_tax:2026")
        self.assertIn("advance_tax:2026-06-15", entry["candidates"])
        # Corrected to the instalment the user names: that one only is done, and nothing is left to correct.
        _, out = cli(close, "calendar", {**data, "done": ["advance_tax:2026-06-15"]})
        self.assertEqual(([r["status"] for r in out["rows"]], out["ambiguous_done"]), (["done", "overdue", "overdue", "upcoming"], []))
        # A year key of a rule with one date is not ambiguous.
        _, out = cli(close, "calendar", {**data, "registrations": ["llp"], "done": ["llp_accounts:2026"]})
        self.assertEqual(out["ambiguous_done"], [])
        self.assertIn("done", [r["status"] for r in out["rows"]])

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
