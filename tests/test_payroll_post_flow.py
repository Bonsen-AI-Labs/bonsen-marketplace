"""The steps of skills/payroll/references/post.md, written as code and run against a made-up
accounting app. It proves that a run cut off after the journal reached the app, or after the
history was saved, is finished by the next run: one journal, one history line, one payout list.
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
for part in ("state", "payroll", "ledger"):
    sys.path.insert(0, str(ROOT / "engine" / part))
import finance_state as fs  # noqa: E402
import journals  # noqa: E402
import payroll  # noqa: E402

TABLE = {"year_start_month": 4, "standard_deduction": 50000, "cess_percent": 4,
         "slabs": [{"up_to": 300000, "rate": 0}, {"up_to": 600000, "rate": 10}, {"up_to": None, "rate": 20}]}
MONTH = "2026-10"
REF = f"PAYROLL-{MONTH}"
KEY = f"journal:{REF}"


def call(module, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        module.main([str(a) for a in argv])
    return json.loads(out.getvalue())


class Stopped(Exception):
    """The run was cut off here."""


class FakeBooks:
    def __init__(self):
        self.journals = {}    # id -> journal
        self.stop_at = None

    def stop(self, point):
        if self.stop_at == point:
            self.stop_at = None
            raise Stopped(point)

    def create_journal(self, payload):
        self.stop("before_create")  # `started` is logged, the call never reached the app
        journal_id = f"J-{len(self.journals) + 1}"
        self.journals[journal_id] = json.loads(json.dumps(payload))
        self.stop("after_create")  # the app has the journal, the answer never arrived
        return journal_id

    def find(self, reference):
        return [i for i, j in self.journals.items() if j["reference"] == reference]


def post_payroll(app, entity, chart):
    """post.md, step by step. Returns what the report would say."""
    m = entity / MONTH
    posted = m / "payroll" / "posted.json"
    # Resume first: a proposal of the month that holds the payroll journal and was approved.
    approved = [e for e in fs.events(m) if e["event"] == "approved" and KEY in e["items"]]
    pid = approved[-1]["proposal"] if approved else "payroll-1"
    ids = ("--month-dir", m, "--proposal", pid, "--item", KEY)
    answer = call(fs, "check", *ids, "--toolkit", "books_app") if approved else {"reason": "not_proposed"}
    if answer.get("reason") == "already_executed":
        journal_id = answer["ref"]                      # the journal is in the books: only the local steps may be missing
        if "payload" not in answer:
            return "needs the user: the approved pay sheet cannot be read back"
    else:
        if not answer.get("ok"):                        # a first run: steps 2 to 4
            result = json.loads((m / "payroll" / "result.json").read_text())
            check_in = m / "payroll" / "journal-check.json"
            check_in.write_text(json.dumps({"journals": [result["journal"]], "accounts": chart, "period": MONTH,
                                            "posted_references": [j["reference"] for j in app.journals.values()]}))
            problems = call(journals, "check", "--in", check_in)
            if not problems["ok"]:
                return "stopped: " + "; ".join(p for j in problems["journals"] for p in j["problems"])
            p = m / "proposals" / f"{pid}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"id": pid, "kind": "payroll", "skill": "payroll", "month": MONTH, "target": {"toolkit": "books_app"},
                                     "items": [{"key": KEY, "action": "create_journal", "payload": result["posting"]}]}))
            call(fs, "approve", *ids[:4], "--approver", "A Reviewer")       # the user said yes
            answer = call(fs, "check", *ids, "--toolkit", "books_app")
        journal = answer["payload"]["journal"]
        progress = answer["progress"] or {"step": None, "ref": ""}
        journal_id = progress["ref"]
        if not journal_id:
            found = app.find(journal["reference"]) if progress["step"] == "started" else []
            if found:                                   # the create reached the app before the run stopped
                journal_id = found[0]
            else:
                call(fs, "step", *ids, "--step", "started")
                journal_id = app.create_journal(journal)
            call(fs, "step", *ids, "--step", "created", "--ref", journal_id)
        if app.journals[journal_id]["lines"] != journal["lines"]:
            return f"needs the user: {journal_id} differs from the approved journal"
        call(fs, "executed", *ids, "--result", "ok", "--ref", journal_id)
        app.stop("after_journal")
    # Steps 5 and 6: from the approved posting, as `check` gave it. Safe to run again.
    posted.write_text(json.dumps(answer["payload"]))
    call(payroll, "record", "--in", posted, "--history", entity / "payroll" / "history.json")
    app.stop("after_history")
    call(payroll, "record", "--in", posted, "--csv", m / "payroll" / "payout.csv")
    call(fs, "status", "--month-dir", m, "--task", "payroll.post", "--status", "done")
    return f"posted: {journal_id}"


class PayrollPostFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.entity = Path(self.tmp.name) / ".finance" / "example-trading"
        m = self.entity / MONTH / "payroll"
        m.mkdir(parents=True)
        (m / "input.json").write_text(json.dumps({
            "month": MONTH, "tax_table": TABLE, "policy": {"leave": {"day_rate": {"basis": "fixed", "days": 30}}, "tax": {"method": "remaining_months"}},
            "employees": [{"id": "E01", "name": "Asha Rao", "monthly_gross": 100000}], "inputs": {"E01": {"unpaid_leave_days": 0}}}))
        self.result = call(payroll, "run", "--in", m / "input.json", "--out", m / "result.json")
        self.chart = [line["account"] for line in self.result["journal"]["lines"]]
        self.app = FakeBooks()

    def post(self):
        return post_payroll(self.app, self.entity, self.chart)

    def finished(self):
        history = json.loads((self.entity / "payroll" / "history.json").read_text())
        payout = (self.entity / MONTH / "payroll" / "payout.csv").read_text().splitlines()
        status = call(fs, "status", "--month-dir", self.entity / MONTH)
        return (len(self.app.journals), history, len(payout) - 1, status["tasks"]["payroll.post"]["status"], status["unfinished"])

    def test_plain_run(self):
        self.assertEqual(self.post(), "posted: J-1")
        self.assertEqual(self.finished(), (1, {MONTH: self.result["month_entry"]}, 1, "done", []))
        self.assertEqual(self.post(), "posted: J-1")              # a second run changes nothing
        self.assertEqual(self.finished()[0], 1)

    def test_a_stop_at_each_point_still_ends_with_one_journal_and_every_file(self):
        for point in ("after_create", "after_journal", "after_history"):
            with self.subTest(point=point):
                self.setUp()
                self.app.stop_at = point
                with self.assertRaises(Stopped):
                    self.post()
                self.assertEqual(len(self.app.journals), 1)       # the journal is in the books
                self.assertFalse((self.entity / MONTH / "payroll" / "payout.csv").exists())
                self.assertEqual(self.post(), "posted: J-1")
                self.assertEqual(self.finished(), (1, {MONTH: self.result["month_entry"]}, 1, "done", []))

    def run_payroll(self, gross):
        """Work out the month for two employees: `gross` is their monthly pay, in order."""
        m = self.entity / MONTH / "payroll"
        (m / "input.json").write_text(json.dumps({
            "month": MONTH, "tax_table": TABLE, "policy": {"leave": {"day_rate": {"basis": "fixed", "days": 30}}, "tax": {"method": "remaining_months"}},
            "employees": [{"id": "E01", "name": "Asha Rao", "monthly_gross": gross[0]}, {"id": "E02", "name": "Ben Roy", "monthly_gross": gross[1]}],
            "inputs": {"E01": {"unpaid_leave_days": 0}, "E02": {"unpaid_leave_days": 0}}}))
        return call(payroll, "run", "--in", m / "input.json", "--out", m / "result.json")

    def test_the_payout_is_the_approved_pay_sheet_also_when_the_result_changed(self):
        approved = self.run_payroll((1200, 800))
        self.chart = [line["account"] for line in approved["journal"]["lines"]]
        for point in ("after_journal", "after_history"):
            with self.subTest(point=point):
                self.app.stop_at = point
                with self.assertRaises(Stopped):
                    self.post()
        # Between the posting and the recovery, payroll is worked out again with the two pays swapped.
        again = self.run_payroll((800, 1200))
        self.assertEqual(again["journal"], approved["journal"])              # the same journal, so the journal check sees nothing
        self.assertNotEqual(again["payments"], approved["payments"])
        self.assertEqual(self.post(), "posted: J-1")
        payout = (self.entity / MONTH / "payroll" / "payout.csv").read_text().splitlines()[1:]
        self.assertEqual(payout, ["E01,Asha Rao,1200.00,SALARY 2026-10 E01", "E02,Ben Roy,800.00,SALARY 2026-10 E02"])
        history = json.loads((self.entity / "payroll" / "history.json").read_text())
        self.assertEqual((history, len(self.app.journals)), ({MONTH: approved["month_entry"]}, 1))
        # A proposal file changed after the write gives no pay sheet back: the run stops for the user.
        p = self.entity / MONTH / "proposals" / "payroll-1.json"
        changed = json.loads(p.read_text())
        changed["items"][0]["payload"]["payments"] = again["payments"]
        p.write_text(json.dumps(changed))
        self.assertIn("needs the user", self.post())
        self.assertEqual((self.entity / MONTH / "payroll" / "payout.csv").read_text().splitlines()[1:], payout)

    def test_a_journal_nobody_here_posted_still_stops_the_run(self):
        self.app.journals["J-9"] = {"reference": REF, "lines": []}   # posted by hand, with no proposal of this month
        self.assertIn("already in the books", self.post())
        self.assertEqual(len(self.app.journals), 1)


class Resumes(unittest.TestCase):
    """A stop before the create reached the app, and a journal approved before the posting held the pay sheet."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.entity = Path(self.tmp.name) / ".finance" / "example-trading"
        self.m = self.entity / MONTH
        (self.m / "payroll").mkdir(parents=True)
        self.app = FakeBooks()

    def run_payroll(self, a, b):
        src = self.m / "payroll" / "input.json"
        src.write_text(json.dumps({
            "month": MONTH, "tax_table": TABLE, "policy": {"leave": {"day_rate": {"basis": "fixed", "days": 30}}, "tax": {"method": "remaining_months"}},
            "employees": [{"id": "A", "name": "Emp A", "monthly_gross": a}, {"id": "B", "name": "Emp B", "monthly_gross": b}],
            "inputs": {"A": {"unpaid_leave_days": 0}, "B": {"unpaid_leave_days": 0}}}))
        return call(payroll, "run", "--in", src, "--out", self.m / "payroll" / "result.json")

    def payout(self):
        return (self.m / "payroll" / "payout.csv").read_text().splitlines()[1:]

    def test_a_stop_after_started_with_no_journal_in_the_app_creates_it_once(self):
        first = self.run_payroll(1200, 800)
        chart = [line["account"] for line in first["journal"]["lines"]]
        self.app.stop_at = "before_create"
        with self.assertRaises(Stopped):
            post_payroll(self.app, self.entity, chart)
        self.assertEqual(self.app.journals, {})
        self.assertEqual([(u["step"], u["ref"]) for u in call(fs, "status", "--month-dir", self.m)["unfinished"]], [("started", "")])
        self.assertEqual(post_payroll(self.app, self.entity, chart), "posted: J-1")
        self.assertEqual(len(self.app.journals), 1)
        self.assertEqual(self.payout(), ["A,Emp A,1200.00,SALARY 2026-10 A", "B,Emp B,800.00,SALARY 2026-10 B"])
        self.assertEqual(call(fs, "status", "--month-dir", self.m)["unfinished"], [])

    def record(self, *more):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = payroll.main(["record", "--in", str(self.m / "payroll" / "posted.json"),
                                 "--csv", str(self.m / "payroll" / "payout.csv"), *map(str, more)])
        return code, json.loads(out.getvalue())

    def test_a_journal_approved_without_its_pay_sheet_needs_the_users_word(self):
        first = self.run_payroll(1200, 800)
        ids = ("--month-dir", self.m, "--proposal", "payroll-1", "--item", KEY)
        prop = self.m / "proposals" / "payroll-1.json"           # saved the old way: the journal alone
        prop.parent.mkdir(parents=True)
        prop.write_text(json.dumps({"id": "payroll-1", "target": {"toolkit": "books_app"},
                                    "items": [{"key": KEY, "action": "create_journal", "payload": first["journal"]}]}))
        call(fs, "approve", *ids[:4], "--approver", "A Reviewer")
        call(fs, "step", *ids, "--step", "started")
        call(fs, "executed", *ids, "--result", "ok", "--ref", "J-1")
        answer = call(fs, "check", *ids, "--toolkit", "books_app")
        self.assertEqual((answer["reason"], answer["payload"]), ("already_executed", first["journal"]))
        (self.m / "payroll" / "posted.json").write_text(json.dumps(answer["payload"]))
        result = self.m / "payroll" / "result.json"
        code, out = self.record()
        self.assertEqual(code, 1)
        self.assertIn("--result", out["error"])
        self.run_payroll(1500, 1000)                            # another journal: never this pay sheet
        self.assertIn("not the approved one", self.record("--result", result, "--confirmed")[1]["error"])
        self.run_payroll(800, 1200)                             # the same journal pays other people: only the user can tell
        code, out = self.record("--result", result)
        self.assertEqual(code, 1)
        self.assertIn('"amount": 800', out["error"])
        self.assertFalse((self.m / "payroll" / "payout.csv").exists())
        self.run_payroll(1200, 800)
        self.assertEqual(self.record("--result", result, "--confirmed")[0], 0)
        self.assertEqual(self.payout(), ["A,Emp A,1200.00,SALARY 2026-10 A", "B,Emp B,800.00,SALARY 2026-10 B"])
        (self.m / "payroll" / "posted.json").write_text(json.dumps(first["posting"]))
        self.assertEqual(self.record("--result", result, "--confirmed")[0], 1)   # a posting with its pay sheet needs neither


if __name__ == "__main__":
    unittest.main()
