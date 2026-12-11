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
        self.assertEqual(run(*ask)[1]["missing"], ["company.currency", "company.gstin", "compliance"])
        self.save(d, compliance={"country": "DE", "entity_type": "company", "year_start_month": 1, "registrations": []})
        # The user says the company has no tax id: that answer is saved, and it is not asked again.
        st = self.save(d, company={"name": "Example Trading", "currency": "EUR", "gstin": ""})
        code, out = run(*ask)
        self.assertEqual((out["complete"], out["missing"], out["can_post"]), (True, [], False))
        st = self.save(d, accounting={"toolkit": "books_app", "workspace": {"id": "W-1", "name": "Example"}})
        self.assertEqual(run(*ask)[1]["can_post"], True)
        if jsonschema:
            jsonschema.validate(st, schema("settings"))
        self.assertEqual(run("settings", "--root", self.root, "--id", "other")[1]["reason"], "unknown_entity")


class MigrateTests(Base):
    def legacy(self, company="Example Trading LLP"):
        (self.root / "settings.json").write_text(json.dumps({"company": {"name": company}}))
        (self.root / "review.json").write_text("{}")
        (self.root / "profile").mkdir()
        (self.root / "profile" / "payroll.md").write_text("rule")
        (self.root / "gather").mkdir()
        (self.root / "gather" / "results.json").write_text("[]")
        m = self.root / "invoices" / "2026-10"
        (m / "work").mkdir(parents=True)
        (m / "results.json").write_text("[]")
        (self.root / "gl").mkdir()
        (self.root / "gl" / "example-trading-llp-2026-10-journals.csv").write_text("own journals")
        (self.root / "recon").mkdir()
        (self.root / "recon" / "main-account-2026-10.json").write_text("{}")

    def contents(self):
        """The contents of every file under the root. Settings gain the entity, so they are left out."""
        return sorted(f.read_bytes() for f in self.root.rglob("*") if f.is_file() and f.name not in (fs.PLAN, "settings.json"))

    def test_dry_run_moves_nothing(self):
        self.legacy()
        code, out = run("migrate", "--root", self.root, "--dry-run")
        self.assertEqual((code, out["migrated"], out["entity"]), (0, False, "example-trading-llp"))
        self.assertTrue((self.root / "settings.json").is_file())
        self.assertFalse((self.root / fs.PLAN).exists())
        self.assertGreaterEqual(len(out["moves"]), 5)
        self.assertTrue(out["moves"][-1]["from"].endswith("settings.json"))

    def test_migrate(self):
        self.legacy()
        code, out = run("migrate", "--root", self.root)
        self.assertEqual(code, 0)
        e = self.root / "example-trading-llp"
        self.assertTrue((e / "2026-10" / "payables" / "results.json").is_file())
        self.assertTrue((e / "2026-10" / "payables" / "work").is_dir())
        self.assertTrue((e / "gather" / "results.json").is_file())
        self.assertTrue((e / "profile" / "payroll.md").is_file())
        self.assertEqual((e / "2026-10" / "bank" / "journals.csv").read_text(), "own journals")
        self.assertTrue((e / "2026-10" / "bank" / "recon-main-account.json").is_file())
        self.assertFalse((self.root / "invoices").exists())
        self.assertFalse((self.root / fs.PLAN).exists())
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
        self.assertFalse((self.root / fs.PLAN).exists())

    def interrupt_after(self, n):
        """Make the n+1th move fail, as if the run was stopped there."""
        real, calls = fs.move, []

        def stop(src, dst):
            if len(calls) >= n:
                raise KeyboardInterrupt
            calls.append(src)
            real(src, dst)

        fs.move = stop
        self.addCleanup(setattr, fs, "move", real)
        return lambda: setattr(fs, "move", real)

    def test_stopped_run_finishes_under_the_same_entity(self):
        for stop_after in (0, 1, 3):
            with self.subTest(stop_after=stop_after):
                self.setUp()
                self.legacy()
                before = self.contents()
                resume = self.interrupt_after(stop_after)
                with self.assertRaises(KeyboardInterrupt):
                    run("migrate", "--root", self.root)
                resume()
                self.assertTrue((self.root / fs.PLAN).is_file())
                self.assertTrue(run("entity", "--root", self.root)[1]["legacy"])
                code, out = run("migrate", "--root", self.root)
                self.assertEqual((code, out["resumed"], out["entity"]), (0, True, "example-trading-llp"))
                self.assertEqual(entities_under(self.root), ["example-trading-llp"])
                self.assertEqual(self.contents(), before)
                self.assertEqual(json.loads((self.root / "example-trading-llp" / "settings.json").read_text())["company"], {"name": "Example Trading LLP"})
                self.assertFalse((self.root / fs.PLAN).exists())

    def test_settings_moved_but_plan_lost_still_keeps_the_owner(self):
        # The state the first version could leave: settings in the entity, the rest in the root, no plan.
        self.legacy()
        e = self.root / "example-trading-llp"
        e.mkdir()
        (self.root / "settings.json").rename(e / "settings.json")
        _, out = run("entity", "--root", self.root)
        self.assertEqual((out["entity"], out["legacy"]), (None, True))
        code, out = run("migrate", "--root", self.root)
        self.assertEqual((code, out["entity"]), (0, "example-trading-llp"))
        self.assertTrue((e / "2026-10" / "payables" / "results.json").is_file())
        self.assertTrue((e / "2026-10" / "bank" / "recon-main-account.json").is_file())
        self.assertFalse((self.root / "company").exists())

    def test_no_owner_is_refused_not_guessed(self):
        (self.root / "invoices" / "2026-10").mkdir(parents=True)
        code, out = run("migrate", "--root", self.root)
        self.assertEqual((code, out["reason"]), (1, "entity_required"))
        self.entity("alpha"); self.entity("beta")
        code, out = run("migrate", "--root", self.root)
        self.assertEqual((code, out["reason"], out["entities"]), (1, "entity_required", ["alpha", "beta"]))
        code, out = run("migrate", "--root", self.root, "--id", "beta")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "beta" / "2026-10" / "payables").is_dir())

    def test_only_bank_files_left_are_still_found(self):
        e = self.entity()
        (self.root / "recon").mkdir()
        (self.root / "recon" / "main-account-2026-10.json").write_text("{}")
        self.assertTrue(run("entity", "--root", self.root)[1]["legacy"])
        self.assertEqual(run("migrate", "--root", self.root)[0], 0)
        self.assertTrue((e / "2026-10" / "bank" / "recon-main-account.json").is_file())

    def test_unresolved_moves_are_reported_and_nothing_is_lost(self):
        self.legacy()
        resume = self.interrupt_after(1)
        with self.assertRaises(KeyboardInterrupt):
            run("migrate", "--root", self.root)
        resume()
        # While the run was stopped, a different file appeared where a planned move goes.
        clash = self.root / "example-trading-llp" / "review.json"
        clash.parent.mkdir(parents=True, exist_ok=True)
        if not clash.exists():
            clash.write_text('{"other": true}')
        else:
            (self.root / "example-trading-llp" / "2026-10" / "bank").mkdir(parents=True)
            clash = self.root / "example-trading-llp" / "2026-10" / "bank" / "recon-main-account.json"
            clash.write_text('{"other": true}')
        code, out = run("migrate", "--root", self.root)
        self.assertEqual((code, out["reason"]), (1, "unresolved_moves"))
        self.assertEqual([u["reason"] for u in out["unresolved"]], ["destination_differs"])
        self.assertTrue(Path(out["unresolved"][0]["from"]).is_file())
        self.assertEqual(clash.read_text(), '{"other": true}')
        self.assertTrue((self.root / fs.PLAN).is_file())

    def test_journals_stay_with_their_client(self):
        self.legacy(company="Client A")
        gl = self.root / "gl"
        (gl / "example-trading-llp-2026-10-journals.csv").unlink()
        (gl / "client-a-2026-11-journals.csv").write_text("journals of A")
        (gl / "client-b-2026-11-journals.csv").write_text("journals of B")
        code, out = run("migrate", "--root", self.root, "--dry-run")
        self.assertEqual([(u["client"], u["month"]) for u in out["unassigned"]], [("client-b", "2026-11")])
        self.assertFalse(any("client-b" in m["from"] for m in out["moves"]))
        self.assertEqual(run("migrate", "--root", self.root)[0], 0)
        # A's workflow opens bank/journals.csv in its own month folder.
        self.assertEqual((self.root / "client-a" / "2026-11" / "bank" / "journals.csv").read_text(), "journals of A")
        # B has no entity yet: its file is named and stays where it was.
        self.assertEqual((gl / "client-b-2026-11-journals.csv").read_text(), "journals of B")
        _, out = run("entity", "--root", self.root)
        self.assertEqual((out["entity"], out["legacy"]), ("client-a", False))
        self.assertEqual(out["unassigned"][0]["client"], "client-b")
        # A map to an entity that does not exist is refused.
        code, out = run("migrate", "--root", self.root, "--map", "client-b=client-b")
        self.assertEqual((code, out["reason"]), (1, "unknown_entity"))
        self.entity("client-b")
        code, out = run("migrate", "--root", self.root)
        self.assertEqual(code, 0)
        self.assertEqual((self.root / "client-b" / "2026-11" / "bank" / "journals.csv").read_text(), "journals of B")
        self.assertEqual((self.root / "client-a" / "2026-11" / "bank" / "journals.csv").read_text(), "journals of A")
        self.assertFalse(gl.exists())

    def test_shared_company_name_requires_an_explicit_journal_owner(self):
        for entity in ("north", "south"):
            settings = self.entity(entity) / "settings.json"
            data = json.loads(settings.read_text())
            data["company"]["name"] = "Example Trading"
            settings.write_text(json.dumps(data))
        source = self.root / "gl" / "example-trading-2026-11-journals.csv"
        source.parent.mkdir()
        source.write_text("south journals")

        code, preview = run("migrate", "--root", self.root, "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(preview["moves"], [])
        self.assertEqual([row["file"] for row in preview["unassigned"]], [str(source)])
        code, _ = run("migrate", "--root", self.root, "--map", "example-trading=south")
        self.assertEqual(code, 0)
        self.assertEqual((self.root / "south/2026-11/bank/journals.csv").read_text(), "south journals")
        self.assertFalse((self.root / "north/2026-11/bank/journals.csv").exists())

    def test_journal_owner_by_map(self):
        self.legacy(company="Client A")
        self.entity("second-client")
        (self.root / "gl" / "sc-2026-11-journals.csv").write_text("journals of the second client")
        code, out = run("migrate", "--root", self.root, "--map", "sc=second-client")
        self.assertEqual((code, out["unassigned"]), (0, [{"file": str(self.root / "gl" / "example-trading-llp-2026-10-journals.csv"), "client": "example-trading-llp", "month": "2026-10"}]))
        self.assertEqual((self.root / "second-client" / "2026-11" / "bank" / "journals.csv").read_text(), "journals of the second client")

    def test_saved_workbook_links_follow_the_move(self):
        self.legacy()
        review = self.root / "review"
        review.mkdir()
        (review / "invoices-fy.csv").write_text("File,Decision\ninv-001.pdf,approved\n")
        work = self.root.parent
        (self.root / "review.json").write_text(json.dumps({
            "FY 2026-27": {"format": "file", "link": ".finance/review/invoices-fy.csv"},
            "FY 2025-26": {"format": "sheet", "link": "https://sheets.example/review/abc"},
            "FY 2024-25": {"format": "file", "link": str(review / "invoices-fy.csv")}}))
        (self.root / "gather.json").write_text(json.dumps({"FY 2026-27": {"format": "file", "link": "gather/results.json"}}))
        code, out = run("migrate", "--root", self.root)
        self.assertEqual((code, out["links_remapped"]), (0, 3))
        e = self.root / "example-trading-llp"
        index = json.loads((e / "review.json").read_text())
        link = index["FY 2026-27"]["link"]
        self.assertEqual(link, ".finance/example-trading-llp/review/invoices-fy.csv")
        self.assertIn("inv-001.pdf,approved", (work / link).read_text())
        self.assertIn("inv-001.pdf,approved", Path(index["FY 2024-25"]["link"]).read_text())
        self.assertEqual(index["FY 2025-26"]["link"], "https://sheets.example/review/abc")
        gather = json.loads((e / "gather.json").read_text())
        self.assertTrue((self.root / gather["FY 2026-27"]["link"]).is_file())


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
        self.assertEqual((out["proposal"], out["payload"]), ("bills-1", {"total": 100}))   # the approved values, for steps after the write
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
        out = run("check", "--month-dir", self.m, "--proposal", "bills-2", "--item", self.k1, "--toolkit", "books_app")[1]
        self.assertEqual((out["reason"], out["proposal"], "payload" in out), ("already_executed", "bills-1", False))   # the values are given only to the proposal that wrote them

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


class LockCycleTests(Base):
    """Lock, reopen, lock again: each lock of a month is its own write."""

    def setUp(self):
        super().setUp()
        self.m = self.entity() / "2026-11"

    def lock(self, pid, key):
        p = self.m / "proposals" / f"{pid}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"id": pid, "kind": "lock", "skill": "close-month", "month": "2026-11", "target": TARGET,
                                 "items": [{"key": key, "action": "lock_period", "payload": {"lock_date": "2026-11-30"}}]}))
        ids = ("--month-dir", self.m, "--proposal", pid, "--item", key)
        run("approve", "--month-dir", self.m, "--proposal", pid, "--approver", "A Reviewer", "--at", AT)
        code, out = run("check", *ids, "--toolkit", "books_app")
        if code == 0:
            run("executed", *ids, "--result", "ok", "--ref", "L-1", "--at", AT)
            run("status", "--month-dir", self.m, "--task", "close-month.lock", "--status", "done", "--at", AT)
        return code, out

    def test_lock_reopen_lock_again_and_a_retry(self):
        self.assertEqual(run("status", "--month-dir", self.m)[1]["lock_cycle"], 1)
        self.assertEqual(self.lock("lock-1", "lock:2026-11:1")[0], 0)
        # A second try of the same lock, also under a new proposal, writes nothing.
        code, out = self.lock("lock-2", "lock:2026-11:1")
        self.assertEqual((code, out["reason"]), (1, "already_executed"))

        code, out = run("reopen", "--month-dir", self.m, "--approver", "A Reviewer", "--reason", "a late bill", "--at", AT)
        self.assertEqual((code, out["lock_cycle"], out["lock_item"]), (0, 2, "lock:2026-11:2"))
        st = run("status", "--month-dir", self.m)[1]
        self.assertEqual((st["lock_cycle"], st["tasks"]["close-month.lock"]["status"], st["ready_to_close"]), (2, "in_progress", False))
        self.assertIn("a late bill", st["tasks"]["close-month.lock"]["note"])

        # The old lock stays written; the new cycle is a new write and needs its own yes.
        self.assertEqual(self.lock("lock-3", "lock:2026-11:1")[1]["reason"], "already_executed")
        self.assertEqual(self.lock("lock-4", out["lock_item"])[0], 0)
        code, again = self.lock("lock-5", out["lock_item"])
        self.assertEqual((code, again["reason"]), (1, "already_executed"))
        self.assertEqual(run("status", "--month-dir", self.m)[1]["lock_cycle"], 2)
        if jsonschema:
            for line in (self.m / "approvals.jsonl").read_text().splitlines():
                jsonschema.validate(json.loads(line), schema("approval-event"))
            jsonschema.validate(json.loads((self.m / "close.json").read_text()), schema("close"))

    def test_the_tracker_agrees_with_the_approval_log(self):
        lock_done = ("status", "--month-dir", self.m, "--task", "close-month.lock", "--status", "done", "--at", AT)
        task = ("status", "--month-dir", self.m, "--task", "ap-bills.post", "--at", AT)
        # No lock was written: the tracker cannot say the month is locked. An approval alone is not a lock.
        code, out = run(*lock_done)
        self.assertEqual((code, out["reason"], out["lock_item"]), (1, "lock_not_executed", "lock:2026-11:1"))
        self.assertEqual(run(*task, "--status", "in_progress")[0], 0)
        self.assertEqual(run("status", "--month-dir", self.m, "--task", "close-month.lock", "--status", "pending_approval")[0], 0)
        self.assertEqual(self.lock("lock-1", "lock:2026-11:1")[0], 0)
        # Locked: reading works, the same status again works, a change needs the reopen flow.
        self.assertEqual(run("status", "--month-dir", self.m)[1]["tasks"]["close-month.lock"]["status"], "done")
        self.assertEqual(run(*lock_done)[0], 0)
        self.assertEqual(run(*task, "--status", "in_progress")[0], 0)
        for change in ((*task, "--status", "done"), ("status", "--month-dir", self.m, "--task", "payroll.run", "--status", "in_progress"),
                       ("status", "--month-dir", self.m, "--task", "close-month.lock", "--status", "in_progress")):
            code, out = run(*change)
            self.assertEqual((code, out["reason"]), (1, "month_locked"))
        self.assertEqual(run("status", "--month-dir", self.m)[1]["lock_cycle"], 1)
        # The same status again is no change at all: the note a person gave to lock, and its time, are kept.
        m2 = self.entity("second-co") / "2026-11"
        self.m, first = m2, self.m
        run("status", "--month-dir", m2, "--task", "ap-bills.post", "--status", "blocked", "--note", "two bills wait for the vendor", "--at", AT)
        self.lock_with_note = "locked with ap-bills.post open: the user said so"
        key = "lock:2026-11:1"
        p = m2 / "proposals" / "lock-1.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"id": "lock-1", "kind": "lock", "skill": "close-month", "month": "2026-11", "target": TARGET,
                                 "items": [{"key": key, "action": "lock_period", "payload": {"lock_date": "2026-11-30"}}]}))
        ids = ("--month-dir", m2, "--proposal", "lock-1", "--item", key)
        run("approve", *ids[:4], "--approver", "A Reviewer", "--at", AT)
        run("executed", *ids, "--result", "ok", "--at", AT)
        done = ("status", "--month-dir", m2, "--task", "close-month.lock", "--status", "done")
        self.assertEqual(run(*done, "--note", self.lock_with_note, "--at", AT)[0], 0)
        before = (m2 / "close.json").read_text()
        for retry in (done, (*done, "--note", self.lock_with_note), (*done, "--at", "2026-12-01T08:00:00Z"),
                      ("status", "--month-dir", m2, "--task", "ap-bills.post", "--status", "blocked", "--note", "two bills wait for the vendor")):
            code, out = run(*retry)
            self.assertEqual((code, out["tasks"]["close-month.lock"]), (0, {"status": "done", "note": self.lock_with_note, "updated_at": AT}))
            self.assertEqual((m2 / "close.json").read_text(), before)
        for new_note in ((*done, "--note", "another reason"),            # a new note is a change: reopen first
                         ("status", "--month-dir", m2, "--task", "ap-bills.post", "--status", "blocked", "--note", "all good now")):
            self.assertEqual(run(*new_note)[1]["reason"], "month_locked")
            self.assertEqual((m2 / "close.json").read_text(), before)
        self.assertEqual(run("status", "--month-dir", m2, "--task", "ap-bills.post", "--status", "done")[1]["reason"], "month_locked")
        self.m = first
        # After a reopen the tasks move again, and `done` waits for the lock of the new cycle.
        run("reopen", "--month-dir", self.m, "--approver", "A Reviewer", "--reason", "a late bill", "--at", AT)
        self.assertEqual(run(*task, "--status", "done")[0], 0)
        code, out = run(*lock_done)
        self.assertEqual((code, out["reason"], out["lock_item"]), (1, "lock_not_executed", "lock:2026-11:2"))
        self.assertEqual(self.lock("lock-2", "lock:2026-11:2")[0], 0)
        self.assertEqual(run("status", "--month-dir", self.m)[1]["tasks"]["close-month.lock"]["status"], "done")

    def test_a_new_note_in_a_locked_month_needs_a_reopen(self):
        why = "locked with ap-bills.post open: the user said so"
        run("status", "--month-dir", self.m, "--task", "ap-bills.post", "--status", "in_progress", "--note", "two bills wait", "--at", AT)
        self.m.joinpath("proposals").mkdir(parents=True, exist_ok=True)
        self.m.joinpath("proposals", "lock-1.json").write_text(json.dumps({"id": "lock-1", "target": TARGET,
            "items": [{"key": "lock:2026-11:1", "action": "lock_period", "payload": {"lock_date": "2026-11-30"}}]}))
        ids = ("--month-dir", self.m, "--proposal", "lock-1", "--item", "lock:2026-11:1")
        run("approve", *ids[:4], "--approver", "A Reviewer", "--at", AT)
        run("executed", *ids, "--result", "ok", "--at", AT)
        lock_done = ("status", "--month-dir", self.m, "--task", "close-month.lock", "--status", "done")
        self.assertEqual(run(*lock_done, "--note", why, "--at", AT)[0], 0)
        saved = (self.m / "close.json").read_bytes()
        later = "2026-12-01T09:00:00Z"
        self.assertEqual(run(*lock_done, "--note", why, "--at", later)[0], 0)          # the same note again: no change
        for change in ((*lock_done, "--note", "another reason", "--at", later),
                       ("status", "--month-dir", self.m, "--task", "ap-bills.post", "--status", "in_progress", "--note", "fixed", "--at", later)):
            code, out = run(*change)
            self.assertEqual((code, out["reason"]), (1, "month_locked"))
        self.assertEqual((self.m / "close.json").read_bytes(), saved)

    def test_reopen_needs_a_locked_month_and_a_reason(self):
        ids = ("reopen", "--month-dir", self.m, "--approver", "A Reviewer")
        self.assertEqual(run(*ids, "--reason", "a late bill")[1]["reason"], "not_locked")
        self.lock("lock-1", "lock:2026-11:1")
        self.assertEqual(run(*ids, "--reason", " ")[1]["reason"], "approver_and_reason_required")
        self.assertEqual(run("status", "--month-dir", self.m)[1]["lock_cycle"], 1)

    def test_a_lock_saved_before_lock_cycles_is_cycle_one(self):
        # Written under the old key: a retry under the new key writes nothing.
        self.assertEqual(self.lock("lock-1", "lock:2026-11")[0], 0)
        for pid, key in (("lock-2", "lock:2026-11:1"), ("lock-3", "lock:2026-11")):
            code, out = self.lock(pid, key)
            self.assertEqual((code, out["reason"]), (1, "already_executed"))
        self.assertEqual(self.lock("lock-4", "lock:2026-11:2")[1]["reason"], "wrong_lock_cycle")   # not reopened
        # Reopen and lock again as usual.
        code, out = run("reopen", "--month-dir", self.m, "--approver", "A Reviewer", "--reason", "a late bill", "--at", AT)
        self.assertEqual((code, out["lock_item"]), (0, "lock:2026-11:2"))
        self.assertEqual(self.lock("lock-5", "lock:2026-11")[1]["reason"], "already_executed")
        self.assertEqual(self.lock("lock-6", "lock:2026-11:3")[1]["reason"], "wrong_lock_cycle")
        self.assertEqual(self.lock("lock-7", "lock:2026-11:2")[0], 0)
        self.assertEqual(self.lock("lock-8", "lock:2026-11:2")[1]["reason"], "already_executed")

    def test_an_unfinished_lock_under_the_old_key_is_finished_under_its_own_proposal(self):
        old = self.m / "proposals" / "lock-1.json"
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text(json.dumps({"id": "lock-1", "kind": "lock", "skill": "close-month", "month": "2026-11", "target": TARGET,
                                   "items": [{"key": "lock:2026-11", "action": "lock_period", "payload": {"lock_date": "2026-11-30"}}]}))
        ids = ("--month-dir", self.m, "--proposal", "lock-1", "--item", "lock:2026-11")
        run("approve", "--month-dir", self.m, "--proposal", "lock-1", "--approver", "A Reviewer", "--at", AT)
        run("step", *ids, "--step", "started", "--at", AT)
        st = run("status", "--month-dir", self.m)[1]
        self.assertEqual([(u["proposal"], u["item"]) for u in st["unfinished"]], [("lock-1", "lock:2026-11")])
        code, out = self.lock("lock-2", "lock:2026-11:1")
        self.assertEqual((code, out["reason"], out["proposal"], out["written_as"], out["step"]), (1, "unfinished_write", "lock-1", "lock:2026-11", "started"))
        # Finished where it started; the new key then sees it as written.
        self.assertEqual(run("check", *ids, "--toolkit", "books_app")[0], 0)
        run("executed", *ids, "--result", "ok", "--ref", "L-1", "--at", AT)
        code, out = run("check", "--month-dir", self.m, "--proposal", "lock-2", "--item", "lock:2026-11:1", "--toolkit", "books_app")
        self.assertEqual((code, out["reason"], out["written_as"]), (1, "already_executed", "lock:2026-11"))


class LocalDocumentTests(Base):
    """A seller with no accounting app: the approved invoice is a file in its own entity folder."""

    def setUp(self):
        super().setUp()
        self.e = self.entity("example-studio")
        self.m = self.e / "2026-11"
        self.key = "invoice:CUST-1:INV-007"

    def save(self, pid="invoices-1", target=None, output="2026-11/receivables/INV-007.pdf", month=None):
        m = month or self.m
        p = m / "proposals" / f"{pid}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        item = {"key": self.key, "action": "render_invoice_pdf", "payload": {"number": "INV-007", "total": "1180.00"}}
        if output:
            item["output"] = output
        data = {"id": pid, "kind": "invoices", "skill": "ar-billing", "month": m.name, "items": [item],
                "target": target or {"toolkit": "local", "workspace": "example-studio"}}
        p.write_text(json.dumps(data))
        run("approve", "--month-dir", m, "--proposal", pid, "--approver", "A Reviewer", "--at", AT)
        return ("--month-dir", m, "--proposal", pid, "--item", self.key), data

    def test_approve_render_register_and_retry(self):
        ids, data = self.save()
        local = ("--toolkit", "local", "--workspace", "example-studio")
        code, out = run("check", *ids, *local)
        self.assertEqual((code, out["target"], out["payload"]["total"]), (0, data["target"], "1180.00"))
        self.assertEqual(Path(out["output"]), self.e / "2026-11" / "receivables" / "INV-007.pdf")
        run("step", *ids, "--step", "rendered", "--ref", out["output"], "--at", AT)
        # A run that stops here sees the step and does not add the invoice to the register twice.
        self.assertEqual(run("check", *ids, *local)[1]["progress"]["step"], "rendered")
        run("step", *ids, "--step", "registered", "--at", AT)
        self.assertEqual(run("check", *ids, *local)[1]["progress"]["steps"], ["rendered", "registered"])
        run("executed", *ids, "--result", "ok", "--ref", out["output"], "--at", AT)
        code, again = run("check", *ids, *local)
        self.assertEqual((code, again["reason"]), (1, "already_executed"))
        # The same invoice in a later proposal is not made a second time.
        later, _ = self.save("invoices-2")
        self.assertEqual(run("check", *later, *local)[1]["reason"], "already_executed")
        if jsonschema:
            jsonschema.validate(data, schema("proposal"))
            for line in (self.m / "approvals.jsonl").read_text().splitlines():
                jsonschema.validate(json.loads(line), schema("approval-event"))

    def test_the_yes_holds_for_one_entity_one_invoice_one_file(self):
        ids, _ = self.save()
        # Another entity cannot use this approval, also with the same proposal file.
        other = self.entity("other-seller") / "2026-11"
        there, _ = self.save(month=other)
        code, out = run("check", *there, "--toolkit", "local", "--workspace", "example-studio")
        self.assertEqual((code, out["reason"], out["now"]["workspace"]), (1, "target_changed", "other-seller"))
        self.assertEqual(run("check", *ids, "--toolkit", "local", "--workspace", "other-seller")[1]["reason"], "target_changed")
        self.assertEqual(run("check", *ids)[1]["reason"], "target_required")
        # Changed values are found.
        now_file = self.m / "now.json"
        now_file.write_text(json.dumps({"number": "INV-007", "total": "1190.00"}))
        code, out = run("check", *ids, "--toolkit", "local", "--workspace", "example-studio", "--payload", now_file)
        self.assertEqual((code, out["reason"]), (1, "payload_changed"))

    def test_a_local_document_needs_its_entity_and_its_file(self):
        self.key = "invoice:CUST-1:INV-008"
        ids, _ = self.save("invoices-3", target={"toolkit": "local"})
        self.assertEqual(run("check", *ids, "--toolkit", "local")[1]["reason"], "target_not_pinned")
        for n, bad in enumerate((None, "../other-seller/INV-009.pdf", "/tmp/INV-009.pdf")):
            self.key = f"invoice:CUST-1:INV-01{n}"
            ids, _ = self.save(f"invoices-1{n}", output=bad)
            code, out = run("check", *ids, "--toolkit", "local", "--workspace", "example-studio")
            self.assertEqual((code, out["reason"]), (1, "output_not_pinned"))

    def test_an_app_invoice_keeps_the_app_checks(self):
        ids, _ = self.save("invoices-4", target={"toolkit": "books_app", "workspace": "W-1"}, output=None)
        self.assertEqual(run("check", *ids, "--toolkit", "local", "--workspace", "example-studio")[1]["reason"], "target_changed")
        code, out = run("check", *ids, "--toolkit", "books_app", "--workspace", "W-1")
        self.assertEqual((code, "output" in out), (0, False))


class ClaimTests(Base):
    """Each expense claim has a lasting id: same-value claims stay apart, a claim sent again is posted once."""

    def setUp(self):
        super().setUp()
        self.e = self.entity()
        self.m = self.e / "2026-11"
        self.files = Path(self.tmp.name) / "receipts"
        self.files.mkdir()

    def receipt(self, name, text):
        p = self.files / name
        p.write_text(text)
        return p

    def claim(self, *more, employee="E-7"):
        return run("claim", "--root", self.root, "--id", "example-trading", "--employee", employee, "--at", AT, *more)

    def post(self, pid, keys):
        self.proposal(self.m, pid, keys=keys)
        code, out = run("approve", "--month-dir", self.m, "--proposal", pid, "--approver", "A Reviewer", "--at", AT)
        self.assertEqual(code, 0, out)
        answers = []
        for k in keys:
            ids = ("--month-dir", self.m, "--proposal", pid, "--item", k)
            code, out = run("check", *ids, "--toolkit", "books_app")
            if code == 0:
                run("executed", *ids, "--result", "ok", "--ref", "X-1", "--at", AT)
            answers.append(out.get("reason", "written"))
        return answers

    def test_two_claims_of_the_same_value_are_two_claims(self):
        # One person, one day, the same amount, two receipts (two taxi rides).
        a = self.claim("--receipt", self.receipt("ride-1.txt", "ride 1, 450.00"))[1]
        b = self.claim("--receipt", self.receipt("ride-2.txt", "ride 2, 450.00"))[1]
        self.assertEqual((a["new"], b["new"], a["same_receipt_as"], b["same_receipt_as"]), (True, True, [], []))
        self.assertNotEqual(a["key"], b["key"])
        self.assertEqual(self.post("claims-1", (a["key"], b["key"])), ["written", "written"])

    def test_a_claim_sent_again_is_posted_once(self):
        first = self.claim("--source", "form-row-12", "--receipt", self.receipt("meal.txt", "meal, 900.00"))[1]
        self.assertEqual(self.post("claims-1", (first["key"],)), ["written"])
        again = self.claim("--source", "form-row-12", "--receipt", self.receipt("meal-copy.txt", "meal, 900.00"))[1]
        self.assertEqual((again["new"], again["id"], again["receipt_changed"]), (False, first["id"], False))
        self.assertEqual(self.post("claims-2", (again["key"],)), ["already_executed"])
        # With no source, the receipt itself names the claim.
        r = self.receipt("fuel.txt", "fuel, 2000.00")
        one, two = self.claim("--receipt", r)[1], self.claim("--receipt", r)[1]
        self.assertEqual((one["new"], two["new"], two["id"]), (True, False, one["id"]))
        self.assertEqual(len(json.loads((self.e / "payables" / "claims.json").read_text())["claims"]), 2)

    def test_the_same_receipt_under_another_claim_is_flagged(self):
        r = self.receipt("hotel.txt", "hotel, 7000.00")
        mine = self.claim("--source", "form-row-1", "--receipt", r)[1]
        # The same person on another form row, and another person, with the same receipt.
        row = self.claim("--source", "form-row-9", "--receipt", r)[1]
        other = self.claim("--receipt", r, employee="E-8")[1]
        self.assertEqual((row["new"], row["same_receipt_as"]), (True, [mine["id"]]))
        self.assertEqual((other["new"], other["same_receipt_as"]), (True, [mine["id"], row["id"]]))
        # A claim that comes back with another receipt is shown as changed.
        changed = self.claim("--source", "form-row-1", "--receipt", self.receipt("hotel-2.txt", "hotel, 7500.00"))[1]
        self.assertEqual((changed["id"], changed["receipt_changed"]), (mine["id"], True))

    def month_post(self, month, pid, key, stop_after=None):
        """Approve and write one claim in a month. `stop_after` cuts the run after that step."""
        m = self.e / month
        self.proposal(m, pid, keys=(key,))
        run("approve", "--month-dir", m, "--proposal", pid, "--approver", "A Reviewer", "--at", AT)
        ids = ("--month-dir", m, "--proposal", pid, "--item", key)
        code, out = run("check", *ids, "--toolkit", "books_app")
        if code:
            return out
        run("step", *ids, "--step", "started", "--at", AT)
        if stop_after == "started":
            return {"stopped": "started"}
        run("executed", *ids, "--result", "ok", "--ref", "X-9", "--at", AT)
        return {"written": month}

    def test_a_posted_claim_is_not_posted_again_in_a_later_month(self):
        key = self.claim("--source", "form-row-3")[1]["key"]
        self.assertEqual(self.month_post("2026-11", "claims-1", key), {"written": "2026-11"})
        # December reads the same form row again: the same id, and the write is refused at every step.
        self.assertEqual(self.claim("--source", "form-row-3")[1]["key"], key)
        out = self.month_post("2026-12", "claims-1", key)
        self.assertEqual((out["reason"], out["month"], out["proposal"], out["ref"]), ("already_executed", "2026-11", "claims-1", "X-9"))
        ids = ("--month-dir", self.e / "2026-12", "--proposal", "claims-1", "--item", key)
        self.assertEqual(run("step", *ids, "--step", "started")[1]["reason"], "already_executed")
        self.assertEqual(run("executed", *ids, "--result", "ok")[1]["reason"], "already_executed")
        self.assertFalse(any(e["event"] != "approved" for e in fs.events(self.e / "2026-12")))

    def test_a_claim_not_posted_moves_to_a_later_month(self):
        key = self.claim("--source", "form-row-4")[1]["key"]
        m = self.e / "2026-11"
        self.proposal(m, "claims-1", keys=(key,))                 # proposed and approved in November, never written
        run("approve", "--month-dir", m, "--proposal", "claims-1", "--approver", "A Reviewer", "--at", AT)
        self.assertEqual(self.month_post("2026-12", "claims-1", key), {"written": "2026-12"})
        code, out = run("check", "--month-dir", m, "--proposal", "claims-1", "--item", key, "--toolkit", "books_app")
        self.assertEqual((code, out["reason"], out["month"]), (1, "already_executed", "2026-12"))

    def test_a_claim_write_that_stopped_is_finished_in_its_own_month(self):
        key = self.claim("--source", "form-row-5")[1]["key"]
        self.assertEqual(self.month_post("2026-11", "claims-1", key, stop_after="started"), {"stopped": "started"})
        out = self.month_post("2026-12", "claims-7", key)         # the app may hold the expense: December cannot start a second one
        self.assertEqual((out["reason"], out["month"], out["proposal"], out["step"]), ("unfinished_write", "2026-11", "claims-1", "started"))
        ids = ("--month-dir", self.e / "2026-11", "--proposal", "claims-1", "--item", key)
        self.assertEqual(run("check", *ids, "--toolkit", "books_app")[1]["progress"]["step"], "started")
        run("executed", *ids, "--result", "ok", "--ref", "X-9", "--at", AT)
        self.assertEqual(self.month_post("2026-12", "claims-8", key)["reason"], "already_executed")
        # A write that failed in its month frees the claim for a later one.
        other = self.claim("--source", "form-row-6")[1]["key"]
        self.month_post("2026-11", "claims-2", other, stop_after="started")
        run("executed", "--month-dir", self.e / "2026-11", "--proposal", "claims-2", "--item", other, "--result", "failed", "--at", AT)
        self.assertEqual(self.month_post("2026-12", "claims-9", other), {"written": "2026-12"})

    def test_refusals(self):
        self.assertEqual(self.claim()[1]["reason"], "employee_and_source_or_receipt_required")
        self.assertEqual(self.claim("--source", "row-1", employee=" ")[1]["reason"], "employee_and_source_or_receipt_required")
        code, out = run("claim", "--root", self.root, "--id", "nobody", "--employee", "E-7", "--source", "row-1")
        self.assertEqual((code, out["reason"]), (1, "unknown_entity"))


if __name__ == "__main__":
    unittest.main()
