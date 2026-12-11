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
        journal_id = f"J-{len(self.journals) + 1}"
        self.journals[journal_id] = json.loads(json.dumps(payload))
        self.stop("after_create")  # the app has the journal, the answer never arrived
        return journal_id

    def find(self, reference):
        return [i for i, j in self.journals.items() if j["reference"] == reference]


def post_payroll(app, entity, chart):
    """post.md, step by step. Returns what the report would say."""
    m = entity / MONTH
    result_file = m / "payroll" / "result.json"
    result = json.loads(result_file.read_text())
    # Resume first: a proposal of the month that holds the payroll journal and was approved.
    approved = [e for e in fs.events(m) if e["event"] == "approved" and KEY in e["items"]]
    pid = approved[-1]["proposal"] if approved else "payroll-1"
    ids = ("--month-dir", m, "--proposal", pid, "--item", KEY)
    answer = call(fs, "check", *ids, "--toolkit", "books_app") if approved else {"reason": "not_proposed"}
    if answer.get("reason") == "already_executed":
        journal_id = answer["ref"]                      # the journal is in the books: only the local steps may be missing
    else:
        if not answer.get("ok"):                        # a first run: steps 1 to 3
            check_in = m / "payroll" / "journal-check.json"
            check_in.write_text(json.dumps({"journals": [result["journal"]], "accounts": chart, "period": MONTH,
                                            "posted_references": [j["reference"] for j in app.journals.values()]}))
            problems = call(journals, "check", "--in", check_in)
            if not problems["ok"]:
                return "stopped: " + "; ".join(p for j in problems["journals"] for p in j["problems"])
            p = m / "proposals" / f"{pid}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"id": pid, "kind": "payroll", "skill": "payroll", "month": MONTH, "target": {"toolkit": "books_app"},
                                     "items": [{"key": KEY, "action": "create_journal", "payload": result["journal"]}]}))
            call(fs, "approve", *ids[:4], "--approver", "A Reviewer")       # the user said yes
            answer = call(fs, "check", *ids, "--toolkit", "books_app")
        payload = answer["payload"]
        progress = answer["progress"] or {"step": None, "ref": ""}
        journal_id = progress["ref"]
        if not journal_id:
            found = app.find(payload["reference"]) if progress["step"] == "started" else []
            if found:                                   # the create reached the app before the run stopped
                journal_id = found[0]
            else:
                call(fs, "step", *ids, "--step", "started")
                journal_id = app.create_journal(payload)
            call(fs, "step", *ids, "--step", "created", "--ref", journal_id)
        if app.journals[journal_id]["lines"] != payload["lines"]:
            return f"needs the user: {journal_id} differs from the approved journal"
        call(fs, "executed", *ids, "--result", "ok", "--ref", journal_id)
        app.stop("after_journal")
    # Steps 4 and 5: safe to run again.
    call(payroll, "record", "--in", result_file, "--history", entity / "payroll" / "history.json")
    app.stop("after_history")
    call(payroll, "record", "--in", result_file, "--csv", m / "payroll" / "payout.csv")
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

    def test_a_journal_nobody_here_posted_still_stops_the_run(self):
        self.app.journals["J-9"] = {"reference": REF, "lines": []}   # posted by hand, with no proposal of this month
        self.assertIn("already in the books", self.post())
        self.assertEqual(len(self.app.journals), 1)


if __name__ == "__main__":
    unittest.main()
