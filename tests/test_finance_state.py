"""Tests for engine/state/finance_state.py. Every name and number here is made up.

Run: python3 -m unittest discover -s tests
The schema checks need the jsonschema package and are skipped without it.
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "state"))
import finance_state as fs  # noqa: E402

try:
    import jsonschema
except ImportError:  # pragma: no cover
    jsonschema = None

AT = "2026-11-05T10:00:00Z"
TARGET = {"toolkit": "books_app"}


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fs.main([str(a) for a in argv])
    return code, json.loads(out.getvalue())


def schema(name):
    return json.loads((ROOT / "schemas" / f"{name}.schema.json").read_text())


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / ".finance"
        self.root.mkdir()

    def entity(self, name="example-trading"):
        d = self.root / name
        d.mkdir()
        (d / "settings.json").write_text(json.dumps({"entity": {"id": name, "name": name}, "company": {"name": name}}))
        return d

    def proposal(self, month_dir, pid="bills-1", keys=("bill:VENDOR1:INV-1", "bill:VENDOR2:INV-9"), target=TARGET):
        p = month_dir / "proposals" / f"{pid}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        data = {"id": pid, "kind": "bills", "skill": "ap-bills", "month": month_dir.name,
                "items": [{"key": k, "action": "create_draft_bill", "payload": {"total": 100}} for k in keys]}
        if target:  # an app with one workspace pins the app only
            data["target"] = target
        p.write_text(json.dumps(data))
        return p, data


class EntityTests(Base):
    def test_settings_never_discovers_siblings(self):
        self.entity("selected")
        self.entity("private-sibling")
        with patch.object(Path, "iterdir", side_effect=AssertionError("directory enumeration")), \
                patch.object(fs, "entities", side_effect=AssertionError("entity discovery")):
            code, out = run("settings", "--root", self.root, "--id", "selected")
            self.assertEqual(code, 0)
            self.assertEqual(out["entity"], "selected")
            code, out = run("settings", "--root", self.root, "--id", "absent")
            self.assertEqual(code, 1)
            self.assertEqual(out, {"ok": False, "reason": "unknown_entity"})

    def test_settings_rejects_traversal_and_symlinked_company_files(self):
        selected = self.entity("selected")
        sibling = self.entity("private-sibling")
        for value in ("../private-sibling", "/private-sibling", "Selected"):
            code, out = run("settings", "--root", self.root, "--id", value)
            self.assertEqual(code, 1)
            self.assertEqual(out["reason"], "bad_entity")
        (self.root / "alias").symlink_to(sibling, target_is_directory=True)
        code, out = run("settings", "--root", self.root, "--id", "alias")
        self.assertEqual(code, 1)
        self.assertEqual(out["reason"], "unknown_entity")
        (selected / "settings.json").unlink()
        (selected / "settings.json").symlink_to(sibling / "settings.json")
        code, out = run("settings", "--root", self.root, "--id", "selected")
        self.assertEqual(code, 1)
        self.assertEqual(out["reason"], "unsafe_settings")

    def test_none(self):
        code, out = run("entity", "--root", self.root)
        self.assertEqual((code, out["entity"], out["entities"]), (0, None, []))

    def test_single_entity_is_chosen(self):
        self.entity()
        _, out = run("entity", "--root", self.root)
        self.assertEqual(out["entity"], "example-trading")
        self.assertTrue(out["path"].endswith("example-trading"))

    def test_several_need_a_name(self):
        self.entity("alpha"); self.entity("beta")
        _, out = run("entity", "--root", self.root)
        self.assertIsNone(out["entity"])
        self.assertEqual(out["entities"], ["alpha", "beta"])
        _, out = run("entity", "--root", self.root, "--id", "beta")
        self.assertEqual(out["entity"], "beta")
        code, out = run("entity", "--root", self.root, "--id", "gamma")
        self.assertEqual((code, out["reason"]), (1, "unknown_entity"))

    def test_a_schedule_keeps_its_company_when_another_is_added(self):
        self.entity("alpha")
        scheduled = ("entity", "--root", self.root, "--id", "alpha")  # what the saved schedule runs
        self.assertEqual(run(*scheduled)[1]["entity"], "alpha")
        self.entity("beta")
        code, out = run(*scheduled)
        self.assertEqual((code, out["entity"]), (0, "alpha"))
        self.assertTrue(out["path"].endswith("alpha"))
        # With no id nobody can answer "which company", so the script picks neither.
        self.assertIsNone(run("entity", "--root", self.root)[1]["entity"])
        # The company was removed or renamed: the job stops.
        (self.root / "alpha" / "settings.json").unlink()
        code, out = run(*scheduled)
        self.assertEqual((code, out["reason"], out["entities"]), (1, "unknown_entity", ["beta"]))


class SettingsTests(Base):
    def save(self, d, **more):
        st = json.loads((d / "settings.json").read_text())
        st.update(more)
        (d / "settings.json").write_text(json.dumps(st))
        return st

    def test_setup_that_starts_with_only_the_name(self):
        d = self.root / "example-trading"
        d.mkdir()
        # Step 0 of setup saves this much.
        (d / "settings.json").write_text(json.dumps({"entity": {"id": "example-trading", "name": "Example Trading"}, "company": {"name": "Example Trading"}}))
        ask = ("settings", "--root", self.root, "--id", "example-trading")
        code, out = run(*ask)
        self.assertEqual((code, out["complete"], out["can_post"]), (0, False, False))
        self.assertTrue({"company.gstin", "company.currency", "sources", "storage.folder", "review.format"} <= set(out["missing"]))
        self.assertNotIn("company.name", out["missing"])
        self.save(d, sources=[], gather={"auto_upload": False}, review={"format": "inline"},
                  storage={"toolkit": "drive_app", "folder": "/Invoices", "layout": "One folder per month.", "example": "14 Nov 2026 goes to /Invoices/2026-11"})
        self.assertEqual(run(*ask)[1]["missing"], ["company.currency", "company.gstin"])
        # The user says the company has no tax id: that answer is saved, and it is not asked again.
        st = self.save(d, company={"name": "Example Trading", "currency": "EUR", "gstin": ""})
        code, out = run(*ask)
        self.assertEqual((out["complete"], out["missing"], out["can_post"]), (True, [], False))
        st = self.save(d, accounting={"toolkit": "books_app", "workspace": {"id": "W-1", "name": "Example"}})
        self.assertEqual(run(*ask)[1]["can_post"], True)
        if jsonschema:
            jsonschema.validate(st, schema("settings"))
        self.assertEqual(run("settings", "--root", self.root, "--id", "other")[1]["reason"], "unknown_entity")


def entities_under(root):
    return sorted(d.name for d in root.iterdir() if d.is_dir() and (d / "settings.json").is_file())


class StatusTests(Base):
    def test_set_and_read(self):
        m = self.entity() / "2026-10"
        code, out = run("status", "--month-dir", m, "--task", "ap-bills.extract", "--status", "done", "--at", AT)
        self.assertEqual((code, out["ready_to_close"]), (0, True))
        _, out = run("status", "--month-dir", m, "--task", "bank-and-recon.reconcile.main", "--status", "blocked", "--note", "difference 12.50", "--at", AT)
        self.assertEqual(out["open"], ["bank-and-recon.reconcile.main"])
        self.assertFalse(out["ready_to_close"])
        close = json.loads((m / "close.json").read_text())
        self.assertEqual(close["tasks"]["ap-bills.extract"], {"status": "done", "note": "", "updated_at": AT})
        if jsonschema:
            jsonschema.validate(close, schema("close"))

    def test_refusals(self):
        m = self.entity() / "2026-10"
        self.assertEqual(run("status", "--month-dir", m, "--task", "ap-bills.post", "--status", "finished")[1]["reason"], "bad_status")
        self.assertEqual(run("status", "--month-dir", m, "--task", "ap-bills.post", "--status", "blocked")[1]["reason"], "blocked_needs_note")
        self.assertEqual(run("status", "--month-dir", m, "--task", "post", "--status", "done")[1]["reason"], "bad_task")
        self.assertEqual(run("status", "--month-dir", m.parent / "october")[1]["reason"], "month_dir_must_end_in_YYYY-MM")
        self.assertFalse((m / "close.json").exists())


class ApprovalTests(Base):
    def setUp(self):
        super().setUp()
        self.m = self.entity() / "2026-11"
        self.path, self.data = self.proposal(self.m)
        self.k1, self.k2 = (i["key"] for i in self.data["items"])

    def check(self, key):
        return run("check", "--month-dir", self.m, "--proposal", "bills-1", "--item", key, "--toolkit", "books_app")

    def test_nothing_runs_without_approval(self):
        code, out = self.check(self.k1)
        self.assertEqual((code, out["reason"]), (1, "not_approved"))
        code, out = run("executed", "--month-dir", self.m, "--proposal", "bills-1", "--item", self.k1, "--result", "ok")
        self.assertEqual((code, out["reason"]), (1, "not_approved"))
        self.assertFalse((self.m / "approvals.jsonl").exists())

    def test_approve_then_write_once(self):
        code, ev = run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer", "--at", AT)
        self.assertEqual((code, ev["items"]), (0, [self.k1, self.k2]))
        self.assertEqual(self.check(self.k1)[1]["ok"], True)
        run("executed", "--month-dir", self.m, "--proposal", "bills-1", "--item", self.k1, "--result", "ok", "--ref", "B-100", "--at", AT)
        code, out = self.check(self.k1)
        self.assertEqual((code, out["reason"]), (1, "already_executed"))
        self.assertEqual(self.check(self.k2)[0], 0)
        if jsonschema:
            jsonschema.validate(self.data, schema("proposal"))
            for line in (self.m / "approvals.jsonl").read_text().splitlines():
                jsonschema.validate(json.loads(line), schema("approval-event"))

    def test_partial_approval(self):
        run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer", "--item", self.k2)
        self.assertEqual(self.check(self.k1)[1]["reason"], "not_approved")
        self.assertEqual(self.check(self.k2)[0], 0)
        self.assertEqual(run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A", "--item", "bill:X:1")[1]["reason"], "unknown_items")

    def test_partial_approval_keeps_a_key_with_a_comma_whole(self):
        keys = ("bill:Example, Inc:1", "bill:Other Vendor:2", "vendor:Example, Inc")
        self.proposal(self.m, "bills-3", keys=keys)
        code, ev = run("approve", "--month-dir", self.m, "--proposal", "bills-3", "--approver", "A Reviewer",
                       "--item", keys[0], "--item", keys[2])
        self.assertEqual((code, ev["items"]), (0, [keys[0], keys[2]]))
        answers = [run("check", "--month-dir", self.m, "--proposal", "bills-3", "--item", k, "--toolkit", "books_app")[1] for k in keys]
        self.assertEqual([a.get("reason", a.get("ok")) for a in answers], [True, "not_approved", True])

    def test_check_gives_the_approved_values_and_place(self):
        target = {"toolkit": "books_app", "workspace": "W-1"}
        self.proposal(self.m, "bills-4", keys=("bill:V:7",), target=target)
        run("approve", "--month-dir", self.m, "--proposal", "bills-4", "--approver", "A Reviewer")
        base = ("check", "--month-dir", self.m, "--proposal", "bills-4", "--item", "bill:V:7")
        code, out = run(*base)
        self.assertEqual((code, out["reason"], out["missing"]), (1, "target_required", ["toolkit", "workspace"]))
        code, out = run(*base, "--toolkit", "books_app", "--workspace", "W-2")
        self.assertEqual((code, out["reason"], out["approved"]), (1, "target_changed", target))
        code, out = run(*base, "--toolkit", "books_app", "--workspace", "W-1")
        self.assertEqual((code, out["payload"], out["target"], out["action"], out["progress"]),
                         (0, {"total": 100}, target, "create_draft_bill", None))
        now_file = self.m / "now.json"
        now_file.write_text(json.dumps({"total": 100.0}))
        self.assertEqual(run(*base, "--toolkit", "books_app", "--workspace", "W-1", "--payload", now_file)[0], 0)
        now_file.write_text(json.dumps({"total": 120}))
        code, out = run(*base, "--toolkit", "books_app", "--workspace", "W-1", "--payload", now_file)
        self.assertEqual((code, out["reason"]), (1, "payload_changed"))

    def test_steps_show_where_a_write_stopped(self):
        run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer")
        step = ("step", "--month-dir", self.m, "--proposal", "bills-1", "--item", self.k1, "--at", AT)
        self.assertEqual(run(*step, "--step", "Created!")[1]["reason"], "bad_step")
        self.assertEqual(run("step", "--month-dir", self.m, "--proposal", "bills-1", "--item", "bill:X:1", "--step", "started")[1]["reason"], "unknown_item")
        run(*step, "--step", "started")
        self.assertEqual(self.check(self.k1)[1]["progress"], {"step": "started", "ref": "", "steps": ["started"]})
        run(*step, "--step", "created", "--ref", "B-100")
        run(*step, "--step", "draft")
        self.assertEqual(self.check(self.k1)[1]["progress"], {"step": "draft", "ref": "B-100", "steps": ["started", "created", "draft"]})
        self.assertIsNone(self.check(self.k2)[1]["progress"])
        # A failed result keeps the app's id, so the next run does not create a second bill.
        run("executed", "--month-dir", self.m, "--proposal", "bills-1", "--item", self.k1, "--result", "failed", "--ref", "B-100")
        self.assertEqual(self.check(self.k1)[1]["progress"]["ref"], "B-100")
        run("executed", "--month-dir", self.m, "--proposal", "bills-1", "--item", self.k1, "--result", "ok", "--ref", "B-100")
        code, out = self.check(self.k1)
        self.assertEqual((code, out["reason"], out["ref"]), (1, "already_executed", "B-100"))
        self.assertEqual(run(*step, "--step", "attached")[1]["reason"], "already_executed")
        if jsonschema:
            for line in (self.m / "approvals.jsonl").read_text().splitlines():
                jsonschema.validate(json.loads(line), schema("approval-event"))

    def test_change_after_approval_is_refused(self):
        run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer")
        self.data["items"][0]["payload"]["total"] = 999
        self.path.write_text(json.dumps(self.data))
        self.assertEqual(self.check(self.k1)[1]["reason"], "changed_after_approval")
        run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer")
        self.assertEqual(self.check(self.k1)[0], 0)

    def test_failed_write_can_be_tried_again(self):
        run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer")
        run("executed", "--month-dir", self.m, "--proposal", "bills-1", "--item", self.k1, "--result", "failed")
        self.assertEqual(self.check(self.k1)[0], 0)

    def test_same_key_in_a_later_proposal_is_not_written_twice(self):
        run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer")
        run("executed", "--month-dir", self.m, "--proposal", "bills-1", "--item", self.k1, "--result", "ok")
        self.proposal(self.m, "bills-2", keys=(self.k1,))
        run("approve", "--month-dir", self.m, "--proposal", "bills-2", "--approver", "A Reviewer")
        self.assertEqual(run("check", "--month-dir", self.m, "--proposal", "bills-2", "--item", self.k1, "--toolkit", "books_app")[1]["reason"], "already_executed")

    def test_a_write_that_stopped_is_finished_only_by_its_own_proposal(self):
        run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer")
        run("step", "--month-dir", self.m, "--proposal", "bills-1", "--item", self.k1, "--step", "created", "--ref", "B-100", "--at", AT)
        self.proposal(self.m, "bills-2", keys=(self.k1,))
        run("approve", "--month-dir", self.m, "--proposal", "bills-2", "--approver", "A Reviewer")
        later = ("--month-dir", self.m, "--proposal", "bills-2", "--item", self.k1)
        for argv in (("check", *later, "--toolkit", "books_app"), ("step", *later, "--step", "started"),
                     ("executed", *later, "--result", "ok", "--ref", "B-100")):
            code, out = run(*argv)
            self.assertEqual((code, out["reason"], out["proposal"], out["ref"]), (1, "unfinished_write", "bills-1", "B-100"))
        _, out = run("status", "--month-dir", self.m)
        self.assertEqual(out["unfinished"], [{"proposal": "bills-1", "item": self.k1, "step": "created", "ref": "B-100", "steps": ["created"]}])
        self.assertEqual(self.check(self.k1)[1]["progress"]["ref"], "B-100")  # the proposal that started it goes on
        run("executed", "--month-dir", self.m, "--proposal", "bills-1", "--item", self.k1, "--result", "failed", "--ref", "B-100")
        _, out = run("check", *later, "--toolkit", "books_app")
        self.assertEqual((out["ok"], out["progress"]), (True, None))  # settled: the new proposal starts clean
        self.assertEqual(run("status", "--month-dir", self.m)[1]["unfinished"], [])

    def test_a_proposal_that_pins_no_app_writes_nothing(self):
        self.proposal(self.m, "bills-5", keys=("bill:V:8",), target=None)
        run("approve", "--month-dir", self.m, "--proposal", "bills-5", "--approver", "A Reviewer")
        ids = ("--month-dir", self.m, "--proposal", "bills-5", "--item", "bill:V:8")
        self.assertEqual(run("check", *ids, "--toolkit", "books_app", "--workspace", "W-1")[1]["reason"], "target_not_pinned")
        self.assertEqual(run("step", *ids, "--step", "started")[1]["reason"], "target_not_pinned")

    def test_a_workspace_named_after_the_yes_is_a_change(self):
        ids = ("check", "--month-dir", self.m, "--proposal", "bills-1", "--item", self.k1, "--toolkit", "books_app")
        run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer")
        code, out = run(*ids, "--workspace", "W-2")
        self.assertEqual((code, out["reason"], out["approved"], out["now"]),
                         (1, "target_changed", TARGET, {"toolkit": "books_app", "workspace": "W-2"}))
        self.assertEqual(run(*ids)[1]["target"], TARGET)

    def test_bad_proposals(self):
        self.assertEqual(run("approve", "--month-dir", self.m, "--proposal", "none", "--approver", "A")[1]["reason"], "proposal_not_found")
        self.proposal(self.m, "dup", keys=("a", "a"))
        self.assertEqual(run("approve", "--month-dir", self.m, "--proposal", "dup", "--approver", "A")[1]["reason"], "item_keys_must_be_unique_text")
        self.assertEqual(run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", " ")[1]["reason"], "approver_required")


if __name__ == "__main__":
    unittest.main()
