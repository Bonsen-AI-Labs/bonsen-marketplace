"""Tests for engine/state/migrate_layout.py. Every name and number here is made up.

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
import migrate_layout as ml  # noqa: E402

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

def run_m(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = ml.main([str(a) for a in argv])
    return code, json.loads(out.getvalue())


def entities_under(root):
    return sorted(d.name for d in root.iterdir() if d.is_dir() and (d / "settings.json").is_file())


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


class MigrateTests(Base):
    def legacy(self, company="Example Trading LLP"):
        (self.root / "settings.json").write_text(json.dumps({"company": {"name": company}}))
        (self.root / "review.json").write_text("{}")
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
        return sorted(f.read_bytes() for f in self.root.rglob("*") if f.is_file() and f.name not in (ml.PLAN, "settings.json"))

    def test_dry_run_moves_nothing(self):
        self.legacy()
        code, out = run_m("migrate", "--root", self.root, "--dry-run")
        self.assertEqual((code, out["migrated"], out["entity"]), (0, False, "example-trading-llp"))
        self.assertTrue((self.root / "settings.json").is_file())
        self.assertFalse((self.root / ml.PLAN).exists())
        self.assertGreaterEqual(len(out["moves"]), 5)
        self.assertTrue(out["moves"][-1]["from"].endswith("settings.json"))

    def test_migrate(self):
        self.legacy()
        code, out = run_m("migrate", "--root", self.root)
        self.assertEqual(code, 0)
        e = self.root / "example-trading-llp"
        self.assertTrue((e / "2026-10" / "payables" / "results.json").is_file())
        self.assertTrue((e / "2026-10" / "payables" / "work").is_dir())
        self.assertTrue((e / "gather" / "results.json").is_file())
        self.assertEqual((e / "2026-10" / "bank" / "journals.csv").read_text(), "own journals")
        self.assertTrue((e / "2026-10" / "bank" / "recon-main-account.json").is_file())
        self.assertFalse((self.root / "invoices").exists())
        self.assertFalse((self.root / ml.PLAN).exists())
        settings = json.loads((e / "settings.json").read_text())
        self.assertEqual(settings["entity"], {"id": "example-trading-llp", "name": "Example Trading LLP"})
        if jsonschema:
            jsonschema.validate(settings, schema("settings"))
        self.assertEqual(run("entity", "--root", self.root)[1]["entity"], "example-trading-llp")
        self.assertFalse(run_m("scan", "--root", self.root)[1]["legacy"])
        _, out = run_m("migrate", "--root", self.root)
        self.assertFalse(out["migrated"])

    def test_never_overwrites(self):
        self.legacy()
        d = self.root / "example-trading-llp" / "2026-10" / "payables"
        d.mkdir(parents=True)
        code, out = run_m("migrate", "--root", self.root)
        self.assertEqual((code, out["reason"]), (1, "destination_exists"))
        self.assertTrue((self.root / "invoices" / "2026-10" / "results.json").is_file())
        self.assertFalse((self.root / ml.PLAN).exists())

    def interrupt_after(self, n):
        """Make the n+1th move fail, as if the run was stopped there."""
        real, calls = ml.move, []

        def stop(src, dst):
            if len(calls) >= n:
                raise KeyboardInterrupt
            calls.append(src)
            real(src, dst)

        ml.move = stop
        self.addCleanup(setattr, ml, "move", real)
        return lambda: setattr(ml, "move", real)

    def test_stopped_run_finishes_under_the_same_entity(self):
        for stop_after in (0, 1, 3):
            with self.subTest(stop_after=stop_after):
                self.setUp()
                self.legacy()
                before = self.contents()
                resume = self.interrupt_after(stop_after)
                with self.assertRaises(KeyboardInterrupt):
                    run_m("migrate", "--root", self.root)
                resume()
                self.assertTrue((self.root / ml.PLAN).is_file())
                self.assertTrue(run_m("scan", "--root", self.root)[1]["legacy"])
                code, out = run_m("migrate", "--root", self.root)
                self.assertEqual((code, out["resumed"], out["entity"]), (0, True, "example-trading-llp"))
                self.assertEqual(entities_under(self.root), ["example-trading-llp"])
                self.assertEqual(self.contents(), before)
                self.assertEqual(json.loads((self.root / "example-trading-llp" / "settings.json").read_text())["company"], {"name": "Example Trading LLP"})
                self.assertFalse((self.root / ml.PLAN).exists())

    def test_settings_moved_but_plan_lost_still_keeps_the_owner(self):
        # The state the first version could leave: settings in the entity, the rest in the root, no plan.
        self.legacy()
        e = self.root / "example-trading-llp"
        e.mkdir()
        (self.root / "settings.json").rename(e / "settings.json")
        self.assertTrue(run_m("scan", "--root", self.root)[1]["legacy"])
        code, out = run_m("migrate", "--root", self.root)
        self.assertEqual((code, out["entity"]), (0, "example-trading-llp"))
        self.assertTrue((e / "2026-10" / "payables" / "results.json").is_file())
        self.assertTrue((e / "2026-10" / "bank" / "recon-main-account.json").is_file())
        self.assertFalse((self.root / "company").exists())

    def test_no_owner_is_refused_not_guessed(self):
        (self.root / "invoices" / "2026-10").mkdir(parents=True)
        code, out = run_m("migrate", "--root", self.root)
        self.assertEqual((code, out["reason"]), (1, "entity_required"))
        self.entity("alpha"); self.entity("beta")
        code, out = run_m("migrate", "--root", self.root)
        self.assertEqual((code, out["reason"], out["entities"]), (1, "entity_required", ["alpha", "beta"]))
        code, out = run_m("migrate", "--root", self.root, "--id", "beta")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "beta" / "2026-10" / "payables").is_dir())

    def test_only_bank_files_left_are_still_found(self):
        e = self.entity()
        (self.root / "recon").mkdir()
        (self.root / "recon" / "main-account-2026-10.json").write_text("{}")
        self.assertTrue(run_m("scan", "--root", self.root)[1]["legacy"])
        self.assertEqual(run_m("migrate", "--root", self.root)[0], 0)
        self.assertTrue((e / "2026-10" / "bank" / "recon-main-account.json").is_file())

    def test_unresolved_moves_are_reported_and_nothing_is_lost(self):
        self.legacy()
        resume = self.interrupt_after(1)
        with self.assertRaises(KeyboardInterrupt):
            run_m("migrate", "--root", self.root)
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
        code, out = run_m("migrate", "--root", self.root)
        self.assertEqual((code, out["reason"]), (1, "unresolved_moves"))
        self.assertEqual([u["reason"] for u in out["unresolved"]], ["destination_differs"])
        self.assertTrue(Path(out["unresolved"][0]["from"]).is_file())
        self.assertEqual(clash.read_text(), '{"other": true}')
        self.assertTrue((self.root / ml.PLAN).is_file())

    def test_journals_stay_with_their_client(self):
        self.legacy(company="Client A")
        gl = self.root / "gl"
        (gl / "example-trading-llp-2026-10-journals.csv").unlink()
        (gl / "client-a-2026-11-journals.csv").write_text("journals of A")
        (gl / "client-b-2026-11-journals.csv").write_text("journals of B")
        code, out = run_m("migrate", "--root", self.root, "--dry-run")
        self.assertEqual([(u["client"], u["month"]) for u in out["unassigned"]], [("client-b", "2026-11")])
        self.assertFalse(any("client-b" in m["from"] for m in out["moves"]))
        self.assertEqual(run_m("migrate", "--root", self.root)[0], 0)
        # A's workflow opens bank/journals.csv in its own month folder.
        self.assertEqual((self.root / "client-a" / "2026-11" / "bank" / "journals.csv").read_text(), "journals of A")
        # B has no entity yet: its file is named and stays where it was.
        self.assertEqual((gl / "client-b-2026-11-journals.csv").read_text(), "journals of B")
        self.assertEqual(run("entity", "--root", self.root)[1]["entity"], "client-a")
        _, out = run_m("scan", "--root", self.root)
        self.assertFalse(out["legacy"])
        self.assertEqual(out["unassigned"][0]["client"], "client-b")
        # A map to an entity that does not exist is refused.
        code, out = run_m("migrate", "--root", self.root, "--map", "client-b=client-b")
        self.assertEqual((code, out["reason"]), (1, "unknown_entity"))
        self.entity("client-b")
        code, out = run_m("migrate", "--root", self.root)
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

        code, preview = run_m("migrate", "--root", self.root, "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(preview["moves"], [])
        self.assertEqual([row["file"] for row in preview["unassigned"]], [str(source)])
        code, _ = run_m("migrate", "--root", self.root, "--map", "example-trading=south")
        self.assertEqual(code, 0)
        self.assertEqual((self.root / "south/2026-11/bank/journals.csv").read_text(), "south journals")
        self.assertFalse((self.root / "north/2026-11/bank/journals.csv").exists())

    def test_journal_owner_by_map(self):
        self.legacy(company="Client A")
        self.entity("second-client")
        (self.root / "gl" / "sc-2026-11-journals.csv").write_text("journals of the second client")
        code, out = run_m("migrate", "--root", self.root, "--map", "sc=second-client")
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
        code, out = run_m("migrate", "--root", self.root)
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


if __name__ == "__main__":
    unittest.main()
