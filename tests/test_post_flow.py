"""The posting steps of skills/ap-bills/references/post-bills.md, written as code and run
against a made-up accounting app. It proves that the answers of finance_state.py are enough to
send only approved values, to the approved place, and to end with one bill after a stopped run.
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
sys.path.insert(0, str(ROOT / "engine" / "state"))
import finance_state as fs  # noqa: E402


def state(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fs.main([str(a) for a in argv])
    return json.loads(out.getvalue())


class Stopped(Exception):
    """The run was cut off here."""


class FakeApp:
    """An accounting app with workspaces. A new bill is open until it is set to draft."""

    def __init__(self):
        self.bills = {}       # id -> bill
        self.requests = []    # every create request, as received
        self.stop_at = None   # name of the point where the run is cut off

    def stop(self, point):
        if self.stop_at == point:
            self.stop_at = None
            raise Stopped(point)

    def create_bill(self, workspace, payload):
        self.requests.append((workspace, payload))
        bill_id = f"B-{len(self.bills) + 1}"
        self.bills[bill_id] = {"workspace": workspace, "status": "open", "attached": False, **payload}
        self.stop("after_create")  # the app has the bill, the answer never arrived
        return bill_id

    def find(self, workspace, vendor, number):
        return [(i, b) for i, b in self.bills.items()
                if (b["workspace"], b["vendor"], b["bill_number"]) == (workspace, vendor, number)]

    def set_draft(self, bill_id):
        self.bills[bill_id]["status"] = "draft"

    def attach(self, bill_id):
        self.bills[bill_id]["attached"] = True


def payload_from(record, proposal_id, month):
    """Step 3.2: the values of one bill, built from the working record."""
    return {"vendor": record["vendor"], "bill_number": record["bill_number"], "total": record["total"],
            "account": record["account"], "notes": ["Processed using AI.", f"Approval: {month}/{proposal_id}"]}


def post_bill(app, month_dir, proposal_id, key, record, settings, recover=False):
    """Step 3 of post-bills.md for one bill. Returns what the report would say.
    recover: finish a stopped write from its saved proposal, whatever the record says now."""
    ids = ("--month-dir", month_dir, "--proposal", proposal_id, "--item", key)
    now = ()
    if not recover:
        request = month_dir / "payables" / "work" / "request.json"
        request.parent.mkdir(parents=True, exist_ok=True)
        request.write_text(json.dumps(payload_from(record, proposal_id, month_dir.name)))
        now = ("--payload", request)
    answer = state("check", *ids, "--toolkit", settings["toolkit"], "--workspace", settings["workspace"], *now)
    if not answer.get("ok"):
        return answer["reason"]
    payload, workspace = answer["payload"], answer["target"]["workspace"]  # the only source of the request
    progress = answer["progress"] or {"step": None, "ref": ""}
    bill_id, step = progress["ref"], progress["step"]
    if step == "draft-failed":
        return f"needs the user: {bill_id}"
    if step == "started" and not bill_id:  # the create may have reached the app: look there first
        mine = [i for i, b in app.find(workspace, payload["vendor"], payload["bill_number"]) if payload["notes"][-1] in b["notes"]]
        if mine:
            bill_id, step = mine[0], "created"
            state("step", *ids, "--step", "created", "--ref", bill_id)
        else:
            step = None
    if step is None:
        if app.find(workspace, payload["vendor"], payload["bill_number"]):
            return "already in the app"
        state("step", *ids, "--step", "started")
        bill_id = app.create_bill(workspace, payload)
        state("step", *ids, "--step", "created", "--ref", bill_id)
        step = "created"
        app.stop("after_id_saved")
    if step == "created":
        app.set_draft(bill_id)
        if app.bills[bill_id]["status"] != "draft":
            state("step", *ids, "--step", "draft-failed")
            state("executed", *ids, "--result", "failed", "--ref", bill_id)
            return f"needs the user: {bill_id}"
        state("step", *ids, "--step", "draft")
        step = "draft"
        app.stop("after_draft")
    if step == "draft":
        app.attach(bill_id)
        state("step", *ids, "--step", "attached")
    record["pushed"], record["pushed_status"] = bill_id, app.bills[bill_id]["status"]
    state("executed", *ids, "--result", "ok", "--ref", bill_id)
    return f"created as draft: {bill_id}"


def withhold(app_mode, bill_total, tds):
    """"Tax to withhold" step 5 of post-bills.md for one bill, against an app that takes an exact
    amount ("amount") or only a rate on the whole bill ("rate_only"). Returns (tax the app holds, report)."""
    if not tds["tax"]:
        return 0, "no tax"
    if tds["whole_bill"]:
        held = bill_total * tds["rate"] / 100                      # the app applies its matching tax
    elif app_mode == "amount":
        held = tds["tax"]                                          # the exact amount is sent
    else:
        return 0, "enter by hand"                                  # a rate on the whole bill would be wrong: not set
    return (held, "set") if held == tds["tax"] else (held, "differs: left for the user")   # read back


class WithholdingAmountTests(unittest.TestCase):
    """A bill that crosses a limit is taxed on a part only. The approved payload carries the amount."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / "engine" / "tax"))
        import tds
        table = {"kinds": {"goods": {"code": {"other": "G1"}, "rate": {"other": 0.1}, "threshold": {"annual": 5000000, "on_excess_only": True}},
                           "fee": {"code": {"other": "F1"}, "rate": {"other": 10}}}}
        vendors = {"Mill Supply": {"payee_type": "other", "has_tax_id": True, "resident": True, "paid_this_year": {"goods": 4990000}}}
        rows = tds.bills({"table": table, "vendors": vendors, "bills": [
            {"id": "b1", "vendor": "Mill Supply", "date": "2026-11-10", "kind": "goods", "amount": 20000},
            {"id": "b2", "vendor": "Mill Supply", "date": "2026-11-11", "kind": "fee", "amount": 5000}]})["rows"]
        self.crossing, self.plain = ({k: r[k] for k in ("code", "rate", "taxable_base", "tax", "whole_bill")} for r in rows)

    def test_the_payload_carries_the_amount_and_the_app_holds_it(self):
        self.assertEqual((self.crossing["tax"], self.crossing["taxable_base"]), (10, 10000))
        self.assertEqual(withhold("amount", 20000, self.crossing), (10, "set"))
        self.assertEqual(withhold("amount", 5000, self.plain), (500, "set"))
        self.assertEqual(withhold("rate_only", 5000, self.plain), (500, "set"))

    def test_an_app_that_only_applies_the_rate_never_books_the_whole_bill(self):
        self.assertEqual(withhold("rate_only", 20000, self.crossing), (0, "enter by hand"))   # 20 is never booked
        # A tax applied by the app in another way is caught when the bill is read back.
        self.assertEqual(withhold("amount", 20000, {**self.crossing, "whole_bill": True}), (20, "differs: left for the user"))


class PostFlowTests(unittest.TestCase):
    KEY = "bill:Example, Inc:INV-7"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.m = Path(self.tmp.name) / ".finance" / "example-trading" / "2026-11"
        self.app = FakeApp()
        self.settings = {"toolkit": "books_app", "workspace": "W-1"}
        self.record = {"vendor": "Example, Inc", "bill_number": "INV-7", "total": 1180, "account": "Office Supplies"}
        self.propose("bills-1")
        state("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer", "--item", self.KEY)

    def propose(self, pid):
        p = self.m / "proposals" / f"{pid}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"id": pid, "kind": "bills", "skill": "ap-bills", "month": "2026-11", "target": dict(self.settings),
                                 "items": [{"key": self.KEY, "action": "create_draft_bill", "payload": payload_from(self.record, pid, "2026-11")}]}))

    def post(self, pid="bills-1"):
        return post_bill(self.app, self.m, pid, self.KEY, self.record, self.settings)

    def resume(self):
        """Before anything else in post mode: finish each stopped write under the proposal that started it."""
        said = []
        for w in state("status", "--month-dir", self.m)["unfinished"]:
            saved = json.loads((self.m / "proposals" / f"{w['proposal']}.json").read_text())
            said.append(post_bill(self.app, self.m, w["proposal"], w["item"], self.record, saved["target"], recover=True))
        return said

    def stop_after_the_id_is_saved(self):
        self.app.stop_at = "after_id_saved"
        with self.assertRaises(Stopped):
            self.post()

    def one_good_bill(self):
        self.assertEqual(len(self.app.bills), 1)
        (bill_id, bill), = self.app.bills.items()
        self.assertEqual((bill["status"], bill["attached"], bill["workspace"], bill["total"]), ("draft", True, "W-1", 1180))
        self.assertEqual(self.record["pushed"], bill_id)
        self.assertEqual(self.post(), "already_executed")
        self.assertEqual(len(self.app.requests), 1)

    def test_plain_run(self):
        self.assertEqual(self.post(), "created as draft: B-1")
        self.one_good_bill()

    def test_stopped_at_each_point_still_ends_with_one_draft_bill(self):
        for point in ("after_create", "after_id_saved", "after_draft"):
            with self.subTest(stopped=point):
                self.setUp()
                self.app.stop_at = point
                with self.assertRaises(Stopped):
                    self.post()
                self.assertNotIn("pushed", self.record)
                self.assertEqual(self.post(), "created as draft: B-1")
                self.one_good_bill()

    def test_a_bill_another_person_made_is_not_touched(self):
        self.app.bills["B-9"] = {"workspace": "W-1", "status": "open", "attached": False, "vendor": "Example, Inc",
                                 "bill_number": "INV-7", "total": 1180, "notes": []}
        self.assertEqual(self.post(), "already in the app")
        self.assertEqual((self.app.bills["B-9"]["status"], len(self.app.bills), self.app.requests), ("open", 1, []))

    def test_a_change_after_the_yes_needs_a_new_yes(self):
        self.record["total"] = 2360                       # the user corrects the amount after the yes
        self.assertEqual(self.post(), "payload_changed")
        self.record["total"] = 1180
        self.settings["workspace"] = "W-2"                # the settings now name another workspace
        self.assertEqual(self.post(), "target_changed")
        self.assertEqual(self.app.requests, [])           # nothing reached the app
        self.record["total"] = 2360
        self.propose("bills-2")                           # the changed request is a new proposal
        self.assertEqual(self.post("bills-2"), "not_approved")
        self.assertEqual(self.app.requests, [])
        state("approve", "--month-dir", self.m, "--proposal", "bills-2", "--approver", "A Reviewer")
        self.assertEqual(self.post("bills-2"), "created as draft: B-1")
        workspace, sent = self.app.requests[0]
        self.assertEqual((workspace, sent["total"], sent["notes"][-1]), ("W-2", 2360, "Approval: 2026-11/bills-2"))

    def test_a_new_proposal_for_another_workspace_never_takes_the_stopped_bill(self):
        self.stop_after_the_id_is_saved()
        self.settings["workspace"] = "W-2"
        self.propose("bills-2")
        state("approve", "--month-dir", self.m, "--proposal", "bills-2", "--approver", "A Reviewer")
        self.assertEqual(self.post("bills-2"), "unfinished_write")
        self.assertEqual((len(self.app.requests), self.app.bills["B-1"]["status"]), (1, "open"))
        self.assertEqual(self.resume(), ["created as draft: B-1"])
        self.assertEqual(self.post("bills-2"), "already_executed")
        self.settings["workspace"] = "W-1"
        self.one_good_bill()

    def test_a_changed_proposal_for_the_same_workspace_never_takes_the_stopped_bill(self):
        self.stop_after_the_id_is_saved()
        self.record["total"] = 2360
        self.propose("bills-2")
        state("approve", "--month-dir", self.m, "--proposal", "bills-2", "--approver", "A Reviewer")
        self.assertEqual(self.post("bills-2"), "unfinished_write")
        self.assertEqual(self.app.bills["B-1"]["status"], "open")
        self.assertEqual(self.resume(), ["created as draft: B-1"])   # finished with the values the user said yes to
        self.assertEqual(self.post("bills-2"), "already_executed")
        self.record["total"] = 1180
        self.one_good_bill()

    def test_an_unchanged_stopped_write_is_finished_from_its_proposal(self):
        for point in ("after_create", "after_id_saved", "after_draft"):
            with self.subTest(stopped=point):
                self.setUp()
                self.app.stop_at = point
                with self.assertRaises(Stopped):
                    self.post()
                self.assertEqual(self.resume(), ["created as draft: B-1"])
                self.assertEqual(self.resume(), [])
                self.one_good_bill()


if __name__ == "__main__":
    unittest.main()
