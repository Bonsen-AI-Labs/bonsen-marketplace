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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "state"))
import finance_state as fs  # noqa: E402

try:
    import jsonschema
except ImportError:  # pragma: no cover
    jsonschema = None

AT = "2026-11-05T10:00:00Z"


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
        (d / "settings.json").write_text(json.dumps({"entity": {"id": name, "name": name}, "company": {"name": "Example Trading LLP"}}))
        return d

    def proposal(self, month_dir, pid="bills-1", keys=("bill:VENDOR1:INV-1", "bill:VENDOR2:INV-9")):
        p = month_dir / "proposals" / f"{pid}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        data = {"id": pid, "kind": "bills", "skill": "ap-bills", "month": month_dir.name,
                "items": [{"key": k, "action": "create_draft_bill", "payload": {"total": 100}} for k in keys]}
        p.write_text(json.dumps(data))
        return p, data


class EntityTests(Base):
    def test_none(self):
        code, out = run("entity", "--root", self.root)
        self.assertEqual((code, out["entity"], out["entities"], out["legacy"]), (0, None, [], False))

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


class MigrateTests(Base):
    def legacy(self):
        (self.root / "settings.json").write_text(json.dumps({"company": {"name": "Example Trading LLP"}}))
        (self.root / "review.json").write_text("{}")
        (self.root / "profile").mkdir()
        (self.root / "profile" / "payroll.md").write_text("rule")
        (self.root / "gather").mkdir()
        (self.root / "gather" / "results.json").write_text("[]")
        m = self.root / "invoices" / "2026-10"
        (m / "work").mkdir(parents=True)
        (m / "results.json").write_text("[]")
        (self.root / "gl").mkdir()
        (self.root / "gl" / "example-2026-10-journals.csv").write_text("x")
        (self.root / "recon").mkdir()
        (self.root / "recon" / "main-account-2026-10.json").write_text("{}")

    def test_dry_run_moves_nothing(self):
        self.legacy()
        code, out = run("migrate", "--root", self.root, "--dry-run")
        self.assertEqual((code, out["migrated"], out["entity"]), (0, False, "example-trading-llp"))
        self.assertTrue((self.root / "settings.json").is_file())
        self.assertGreaterEqual(len(out["moves"]), 5)

    def test_migrate(self):
        self.legacy()
        code, out = run("migrate", "--root", self.root)
        self.assertEqual(code, 0)
        e = self.root / "example-trading-llp"
        self.assertTrue((e / "2026-10" / "payables" / "results.json").is_file())
        self.assertTrue((e / "2026-10" / "payables" / "work").is_dir())
        self.assertTrue((e / "gather" / "results.json").is_file())
        self.assertTrue((e / "profile" / "payroll.md").is_file())
        self.assertTrue((e / "2026-10" / "bank" / "example-journals.csv").is_file())
        self.assertTrue((e / "2026-10" / "bank" / "recon-main-account.json").is_file())
        self.assertFalse((self.root / "invoices").exists())
        settings = json.loads((e / "settings.json").read_text())
        self.assertEqual(settings["entity"], {"id": "example-trading-llp", "name": "Example Trading LLP"})
        if jsonschema:
            jsonschema.validate(settings, schema("settings"))
        _, out = run("entity", "--root", self.root)
        self.assertEqual((out["entity"], out["legacy"]), ("example-trading-llp", False))
        _, out = run("migrate", "--root", self.root)
        self.assertFalse(out["migrated"])

    def test_never_overwrites(self):
        self.legacy()
        d = self.root / "example-trading-llp" / "2026-10" / "payables"
        d.mkdir(parents=True)
        code, out = run("migrate", "--root", self.root)
        self.assertEqual((code, out["reason"]), (1, "destination_exists"))
        self.assertTrue((self.root / "invoices" / "2026-10" / "results.json").is_file())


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
        return run("check", "--month-dir", self.m, "--proposal", "bills-1", "--item", key)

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
        run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A Reviewer", "--items", self.k2)
        self.assertEqual(self.check(self.k1)[1]["reason"], "not_approved")
        self.assertEqual(self.check(self.k2)[0], 0)
        self.assertEqual(run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", "A", "--items", "bill:X:1")[1]["reason"], "unknown_items")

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
        self.assertEqual(run("check", "--month-dir", self.m, "--proposal", "bills-2", "--item", self.k1)[1]["reason"], "already_executed")

    def test_bad_proposals(self):
        self.assertEqual(run("approve", "--month-dir", self.m, "--proposal", "none", "--approver", "A")[1]["reason"], "proposal_not_found")
        self.proposal(self.m, "dup", keys=("a", "a"))
        self.assertEqual(run("approve", "--month-dir", self.m, "--proposal", "dup", "--approver", "A")[1]["reason"], "item_keys_must_be_unique_text")
        self.assertEqual(run("approve", "--month-dir", self.m, "--proposal", "bills-1", "--approver", " ")[1]["reason"], "approver_required")


if __name__ == "__main__":
    unittest.main()
