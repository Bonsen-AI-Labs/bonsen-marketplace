"""Tests for engine/records/records.py. Every name and number here is made up.

Run: python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "state"))
sys.path.insert(0, str(ROOT / "engine" / "records"))
import records as rc  # noqa: E402

E = "acme"
M = "2026-11"
PROP = {"id": "bills-1", "kind": "bills", "skill": "ap-bills", "month": M, "target": {"toolkit": "books_app", "workspace": "w1"},
        "items": [{"key": "bill:1", "action": "create_draft_bill", "summary": "one", "payload": {"total": 100}},
                  {"key": "bill:2", "action": "create_draft_bill", "summary": "two", "payload": {"total": 250.5}}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.rows = []
        self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def file(self, name, data):
        p = self.dir / name
        p.write_text(json.dumps(data), encoding="utf-8")
        return str(p)

    def run_cmd(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = rc.main([str(a) for a in argv])
        return code, json.loads(out.getvalue())

    def rows_file(self):
        return self.file("rows.json", self.rows)

    def add(self, *argv):
        """Run a command that makes a row and keep the row, as the skill would save it."""
        code, out = self.run_cmd(*argv)
        self.assertEqual(code, 0, out)
        self.rows.append(out["row"])
        self.n += 1
        return out["row"]

    def make(self, kind, rid, detail, **kw):
        args = ["row", "--rows", self.rows_file(), "--entity", E, "--kind", kind, "--id", rid,
                "--detail", self.file(f"d{self.n}.json", detail)]
        for k, v in kw.items():
            args += ["--" + k.replace("_", "-"), v]
        return self.add(*args)

    def propose(self):
        return self.make("proposal", "bills-1", PROP, month=M, task="ap-bills.post", at="2026-11-05T10:00:00Z")

    def gate(self, cmd, *more):
        return self.run_cmd(cmd, "--rows", self.rows_file(), "--entity", E, *more)


class Chain(Base):
    def test_rows_chain_and_verify(self):
        a = self.make("run", "run-1", {"note": ""}, month=M, task="ap-bills.extract", outcome="in_progress")
        b = self.make("run", "run-2", {"note": ""}, month=M, task="ap-bills.extract", outcome="done")
        self.assertEqual(a["prev_hash"], "")
        self.assertEqual(b["prev_hash"], a["hash"])
        code, out = self.run_cmd("verify", "--rows", self.rows_file(), "--entity", E)
        self.assertEqual((code, out["ok"], out["head"]), (0, True, b["hash"]))

    def test_an_edited_row_is_found_and_stops_new_rows(self):
        self.make("run", "run-1", {"note": ""}, month=M, task="t.x", outcome="done")
        self.make("run", "run-2", {"note": ""}, month=M, task="t.y", outcome="done")
        self.rows[0]["outcome"] = "blocked"  # someone edits it in the store
        code, out = self.run_cmd("verify", "--rows", self.rows_file(), "--entity", E)
        self.assertEqual(code, 1)
        self.assertEqual(out["problems"][0]["problem"], "edited")
        code, out = self.run_cmd("row", "--rows", self.rows_file(), "--entity", E, "--kind", "run", "--id", "run-3",
                                 "--detail", self.file("x.json", {}))
        self.assertEqual((code, out["reason"]), (1, "chain_broken"))

    def test_a_removed_row_is_found(self):
        for i in range(3):
            self.make("run", f"run-{i}", {}, month=M, task="t.x", outcome="done")
        del self.rows[1]
        code, out = self.run_cmd("verify", "--rows", self.rows_file(), "--entity", E)
        self.assertEqual(code, 1)
        self.assertIn("missing_before", [p["problem"] for p in out["problems"]])

    def test_two_rows_with_the_same_place_are_a_fork(self):
        a = self.make("run", "run-1", {}, month=M, task="t.x", outcome="done")
        self.rows.append(dict(a, id="run-2"))  # second row with the same prev_hash
        self.rows[-1]["hash"] = rc.digest(self.rows[-1])
        _, out = self.run_cmd("verify", "--rows", self.rows_file(), "--entity", E)
        self.assertIn("fork", [p["problem"] for p in out["problems"]])

    def test_companies_have_their_own_chains(self):
        self.make("run", "run-1", {}, month=M, task="t.x", outcome="done")
        code, out = self.run_cmd("row", "--rows", self.rows_file(), "--entity", "other", "--kind", "run", "--id", "run-1",
                                 "--detail", self.file("x.json", {}))
        self.assertEqual((code, out["row"]["prev_hash"]), (0, ""))

    def test_never_rewrite_an_id(self):
        self.make("run", "run-1", {}, month=M, task="t.x", outcome="done")
        code, out = self.run_cmd("row", "--rows", self.rows_file(), "--entity", E, "--kind", "run", "--id", "run-1",
                                 "--detail", self.file("x.json", {}))
        self.assertEqual((code, out["reason"]), (1, "id_exists"))

    def test_input_checks(self):
        for kw, reason in ((dict(kind="nope"), "bad_kind"), (dict(outcome="bad"), "bad_outcome"),
                           (dict(outcome="blocked"), "blocked_needs_note"), (dict(month="2026-13"), "bad_month"),
                           (dict(supersedes="ghost"), "supersedes_unknown")):
            args = {"kind": "run", **kw}
            argv = ["row", "--rows", self.rows_file(), "--entity", E, "--id", "r", "--detail", self.file("d.json", {})]
            for k, v in args.items():
                argv += ["--" + k.replace("_", "-"), v]
            code, out = self.run_cmd(*argv)
            self.assertEqual((code, out["reason"]), (1, reason), kw)

    def test_detail_is_split_for_the_page_body(self):
        self.make("summary", "s-1", {"text": "x" * 5000}, month=M)
        code, out = self.run_cmd("row", "--rows", self.rows_file(), "--entity", E, "--kind", "summary", "--id", "s-2",
                                 "--detail", self.file("big.json", {"text": "x" * 5000}))
        self.assertEqual(code, 0)
        self.assertTrue(all(len(s) <= rc.SEGMENT for s in out["segments"]))
        self.assertEqual(json.loads("".join(out["segments"])), {"text": "x" * 5000})


class Shapes(Base):
    def test_rows_fit_the_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema not installed")
        schema = json.loads((ROOT / "schemas" / "record.schema.json").read_text())
        self.make("run", "r1", {"note": ""}, month=M, task="t.x", outcome="done")
        self.make("lesson", "l1", {"mistake": "m", "cause": "c", "rule": "r", "occurrences": 1}, task="t.x")
        self.propose()
        for r in self.rows:
            jsonschema.validate(r, schema)


class Plan(Base):
    def test_create_skip_and_refuse(self):
        self.make("file", "sha-a", {"n": 1}, month=M)
        new = [{"kind": "file", "id": "sha-a", "detail": {"n": 1}}, {"kind": "file", "id": "sha-b", "detail": {}}]
        code, out = self.run_cmd("plan", "--rows", self.rows_file(), "--new", self.file("new.json", new))
        self.assertEqual((out["create"], out["skip"]), (["sha-b"], ["sha-a"]))
        new[0]["detail"] = {"n": 2}
        code, out = self.run_cmd("plan", "--rows", self.rows_file(), "--new", self.file("new.json", new))
        self.assertEqual((code, out["reason"]), (1, "id_exists_with_other_detail"))


class Gate(Base):
    def approve(self, *items):
        args = ["--month", M, "--proposal", "bills-1", "--approver", "Pat"]
        for i in items:
            args += ["--item", i]
        code, out = self.gate("approve", *args)
        self.assertEqual(code, 0, out)
        self.rows.append(out["row"])
        return out["row"]

    def check(self, item, **kw):
        args = ["--proposal", "bills-1", "--item", item, "--toolkit", "books_app", "--workspace", "w1"]
        return self.gate("check", *args)

    def test_nothing_is_writable_before_approval(self):
        self.propose()
        code, out = self.check("bill:1")
        self.assertEqual((code, out["reason"]), (1, "not_approved"))

    def test_approved_item_passes_and_others_do_not(self):
        self.propose()
        self.approve("bill:1")
        code, out = self.check("bill:1")
        self.assertEqual((code, out["ok"], out["payload"]), (0, True, {"total": 100}))
        code, out = self.check("bill:2")
        self.assertEqual(out["reason"], "not_approved")

    def test_wrong_target_is_refused(self):
        self.propose()
        self.approve()
        code, out = self.gate("check", "--proposal", "bills-1", "--item", "bill:1", "--toolkit", "other_app", "--workspace", "w1")
        self.assertEqual(out["reason"], "target_changed")

    def test_payload_change_is_refused_and_number_form_is_not_a_change(self):
        self.propose()
        self.approve()
        same = self.file("same.json", {"total": 100.0})
        diff = self.file("diff.json", {"total": 101})
        args = ["--proposal", "bills-1", "--item", "bill:1", "--toolkit", "books_app", "--workspace", "w1"]
        self.assertEqual(self.gate("check", *args, "--payload", same)[0], 0)
        self.assertEqual(self.gate("check", *args, "--payload", diff)[1]["reason"], "payload_changed")

    def test_write_steps_and_already_executed(self):
        self.propose()
        self.approve()
        step = ["--month", M, "--proposal", "bills-1", "--item", "bill:1"]
        code, out = self.gate("step", *step, "--step", "started")
        self.assertEqual(code, 0, out)
        self.rows.append(out["row"])
        _, st = self.run_cmd("status", "--rows", self.rows_file(), "--entity", E, "--month", M)
        self.assertEqual(st["unfinished"][0]["item"], "bill:1")
        code, out = self.gate("executed", *step, "--result", "ok", "--ref", "B-9")
        self.assertEqual(code, 0, out)
        self.rows.append(out["row"])
        self.assertEqual(self.check("bill:1")[1]["reason"], "already_executed")
        _, st = self.run_cmd("status", "--rows", self.rows_file(), "--entity", E, "--month", M)
        self.assertEqual(st["unfinished"], [])

    def test_a_broken_chain_stops_the_gate(self):
        self.propose()
        self.approve()
        self.rows[0]["detail"]["items"][0]["payload"]["total"] = 1  # the proposal is edited after approval
        code, out = self.check("bill:1")
        self.assertEqual((code, out["reason"]), (1, "chain_broken"))

    def test_approval_of_unknown_item_and_missing_approver(self):
        self.propose()
        code, out = self.gate("approve", "--month", M, "--proposal", "bills-1", "--approver", "Pat", "--item", "bill:9")
        self.assertEqual(out["reason"], "unknown_items")
        code, out = self.gate("approve", "--month", M, "--proposal", "bills-1", "--approver", " ")
        self.assertEqual(out["reason"], "approver_required")


class Status(Base):
    def test_latest_run_per_task_decides(self):
        self.make("run", "r1", {"note": ""}, month=M, task="ap-bills.extract", outcome="in_progress", at="2026-11-01T10:00:00Z")
        self.make("run", "r2", {"note": "no access"}, month=M, task="ap-bills.extract", outcome="blocked", at="2026-11-01T11:00:00Z")
        self.make("run", "r3", {"note": ""}, month=M, task="bank-and-recon.convert", outcome="done", at="2026-11-01T12:00:00Z")
        _, st = self.run_cmd("status", "--rows", self.rows_file(), "--entity", E, "--month", M)
        self.assertEqual(st["tasks"]["ap-bills.extract"]["status"], "blocked")
        self.assertEqual(st["open"], ["ap-bills.extract"])
        self.assertFalse(st["ready_to_close"])


class Lessons(Base):
    def lesson(self, mistake="Retyped a total", task="ap-bills.extract"):
        return self.add("lesson", "--rows", self.rows_file(), "--entity", E, "--task", task, "--mistake", mistake,
                        "--cause", "read the amount by eye", "--rule", "copy the total from the script output")

    def test_a_repeat_supersedes_and_counts(self):
        first = self.lesson()
        again = self.lesson("retyped a TOTAL!")  # same mistake, different case and punctuation
        self.assertEqual(again["supersedes"], first["id"])
        self.assertEqual(again["detail"]["occurrences"], 2)
        _, out = self.run_cmd("lessons", "--rows", self.rows_file(), "--entity", E, "--task", "ap-bills.extract")
        self.assertEqual(len(out["lessons"]), 1)
        self.assertEqual(out["lessons"][0]["occurrences"], 2)

    def test_lessons_are_per_task_and_most_repeated_first(self):
        self.lesson("one")
        self.lesson("two")
        self.lesson("two")
        self.lesson("other task", task="bank-and-recon.convert")
        _, out = self.run_cmd("lessons", "--rows", self.rows_file(), "--entity", E, "--task", "ap-bills.extract")
        self.assertEqual([x["mistake"] for x in out["lessons"]], ["two", "one"])

    def test_without_rows_it_still_prints_the_line_for_a_file(self):
        code, out = self.run_cmd("lesson", "--entity", E, "--task", "t.x", "--mistake", "m", "--cause", "c", "--rule", "r")
        self.assertEqual((code, out["line"], out["repeat"]), (0, "- [t.x] x1 m | cause: c | rule: r", False))

    def test_all_three_parts_are_required(self):
        code, out = self.run_cmd("lesson", "--rows", self.rows_file(), "--entity", E, "--task", "t.x",
                                 "--mistake", "m", "--cause", "", "--rule", "r")
        self.assertEqual((code, out["reason"]), (1, "cause_required"))


class Kpis(Base):
    def test_numbers(self):
        self.make("run", "r1", {"model_tier": "small"}, month=M, task="ap-bills.extract", outcome="done", at="2026-11-01T10:00:00Z")
        self.make("run", "r2", {"model_tier": "small", "note": "x"}, month=M, task="ap-bills.post", outcome="blocked", at="2026-11-01T11:00:00Z")
        self.make("file", "sha-a", {"needs_review": True}, month=M)
        self.make("file", "sha-b", {}, month=M)
        self.propose()
        code, out = self.gate("approve", "--month", M, "--proposal", "bills-1", "--approver", "Pat", "--at", "2026-11-05T10:30:00Z")
        self.rows.append(out["row"])
        code, out = self.gate("executed", "--month", M, "--proposal", "bills-1", "--item", "bill:1", "--result", "ok")
        self.rows.append(out["row"])
        _, k = self.run_cmd("kpis", "--rows", self.rows_file(), "--entity", E, "--month", M)
        self.assertEqual((k["files"], k["files_needing_review"]), (2, 1))
        self.assertEqual((k["tasks"], k["tasks_total"]), ({"done": 1, "blocked": 1}, 2))
        self.assertEqual(k["blocked_by_task"], {"ap-bills.post": 1})
        self.assertEqual((k["writes_ok"], k["median_seconds_to_approval"]), (1, 1800))
        self.assertEqual(k["runs_by_model_tier"], {"small": 2})
        self.assertIn("Tasks done: 1 of 2; blocked: 1", k["callout"])
        self.assertIn("median wait: 0.5 h", k["callout"])


class Context(Base):
    TEXT = ("# Settings\n```json\n{\"entity\": {\"id\": \"acme\", \"name\": \"Acme\"}, \"company\": {\"name\": \"Acme\"}}\n```\n"
            "# Rules\nPay vendors in 30 days.\n# Preferences\nShort reports.\n# Lessons\n- [t.x] x2 a | cause: b | rule: c\n")

    def test_markdown(self):
        p = self.dir / "ctx.md"
        p.write_text(self.TEXT, encoding="utf-8")
        code, out = self.run_cmd("context", "--file", p)
        self.assertEqual((code, out["settings"]["company"]["name"], out["rules"]), (0, "Acme", "Pay vendors in 30 days."))
        self.assertEqual(out["missing_sections"], [])
        self.assertTrue(out["lessons"].startswith("- [t.x] x2"))

    def test_docx(self):
        paras = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in self.TEXT.replace("```json", "").replace("```", "").splitlines())
        xml = f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{paras}</w:body></w:document>'
        p = self.dir / "ctx.docx"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("word/document.xml", xml)
        code, out = self.run_cmd("context", "--file", p)
        self.assertEqual((code, out["settings"]["entity"]["id"], out["preferences"]), (0, "acme", "Short reports."))

    def test_settings_must_be_json(self):
        p = self.dir / "bad.md"
        p.write_text("# Settings\nnot json\n# Rules\n", encoding="utf-8")
        code, out = self.run_cmd("context", "--file", p)
        self.assertEqual((code, out["reason"]), (1, "settings_not_json"))


if __name__ == "__main__":
    unittest.main()
