"""Offline declaration checks. No connectors, credentials or tenant data."""

import copy
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((ROOT / "workflows.json").read_text())
        cls.schema = json.loads((ROOT / "schemas/workflows.schema.json").read_text())

    def validate(self, manifest, root=ROOT):
        return subprocess.run(
            ["node", "--input-type=module", "-e",
             "import {validateWorkflows} from './scripts/validate-workflows.mjs';"
             "import {readFileSync} from 'node:fs';"
             "const errors=validateWorkflows(process.argv[1],JSON.parse(readFileSync(0,'utf8')));"
             "console.log(errors.join('\\n'));process.exit(errors.length?1:0);", str(root)],
            cwd=ROOT, input=json.dumps(manifest), capture_output=True, text=True,
        )

    def test_manifest_matches_schema_and_repository(self):
        jsonschema.Draft202012Validator.check_schema(self.schema)
        jsonschema.validate(self.manifest, self.schema)
        result = self.validate(self.manifest)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        modes = [(w["id"], m["id"]) for w in self.manifest["workflows"] for m in w["modes"]]
        self.assertEqual(set(modes), {
            ("setup", "setup"), *(('ap-bills', m) for m in ('gather', 'scan', 'extract', 'post', 'summary')),
            *(('bank-and-recon', m) for m in ('convert', 'code', 'reconcile')),
        })
        enabled = [(w["id"], m["id"]) for w in self.manifest["workflows"] for m in w["modes"] if m["hosted"]["enabled"]]
        self.assertEqual(enabled, [("setup", "setup"), ("ap-bills", "extract")])

    def test_rejects_unsafe_or_incomplete_declarations(self):
        def extract(doc):
            return doc["workflows"][1]["modes"][2]

        mutations = {
            "unknown field": lambda d: d.update(unrecognised=True),
            "model field": lambda d: extract(d).update(model="small"),
            "nested model": lambda d: extract(d)["hosted"].update(model="small"),
            "duplicate workflow": lambda d: d["workflows"].append(copy.deepcopy(d["workflows"][0])),
            "duplicate mode": lambda d: d["workflows"][1]["modes"].append(copy.deepcopy(extract(d))),
            "missing mode": lambda d: d["workflows"][1]["modes"].pop(),
            "enable post": lambda d: d["workflows"][1]["modes"][3]["hosted"].update(enabled=True),
            "post without host controls": lambda d: d["workflows"][1]["modes"][3].pop("host_controls"),
            "post allows the workbench": lambda d: d["workflows"][1]["modes"][3]["host_controls"].update(forbidden_tools=["SOME_OTHER_TOOL"]),
            "disabled without reason": lambda d: d["workflows"][1]["modes"][0]["hosted"].update(reason=""),
            "accounting flag": lambda d: extract(d).update(accounting_write=True),
            "accounting mutation": lambda d: extract(d)["permissions"][1]["write"].append({"action": "create_bill", "scope": "workspace"}),
            "storage mutation": lambda d: extract(d)["permissions"][0]["write"].append({"action": "upload", "scope": "folder"}),
            "extra review operation": lambda d: extract(d)["permissions"][2]["write"].append({"action": "create_workbook", "scope": "any"}),
            "unscoped read": lambda d: extract(d)["permissions"][0]["read"][0].update(scope="any"),
            "path traversal": lambda d: extract(d)["references"].append("../AGENTS.md"),
            "missing reference": lambda d: extract(d)["references"].append("skills/ap-bills/references/missing.md"),
            "wrong reference order": lambda d: d["workflows"][1]["modes"][1]["references"].reverse(),
            "foreign script": lambda d: extract(d)["engine_capabilities"][0].update(module="bank/convert_statement.py"),
            "unsafe state operation": lambda d: extract(d)["engine_capabilities"][0]["operations"].append("approve"),
            "no month": lambda d: extract(d).update(inputs=[i for i in extract(d)["inputs"] if i["id"] != "month"]),
            "no skip proof": lambda d: extract(d).update(acceptance=[a for a in extract(d)["acceptance"] if a["id"] != "skip-only-rerun"]),
            "duplicate criterion": lambda d: extract(d)["acceptance"].append(copy.deepcopy(extract(d)["acceptance"][0])),
            "unknown close status": lambda d: d["outcomes"].update(completed="complete"),
            "unknown criterion": lambda d: extract(d)["acceptance"][0].update(id="unsupported-check"),
            "competing predicate": lambda d: extract(d)["acceptance"][0].update(predicate="always succeeds"),
            "competing evidence": lambda d: extract(d)["acceptance"][0].update(evidence=["model-assertion"]),
            "duplicate apps metadata": lambda d: extract(d).update(apps=["storage", "accounting", "review"]),
            "optional entity": lambda d: extract(d)["inputs"][0].update(required=False),
            "untyped month": lambda d: extract(d)["inputs"][1].update(type="object"),
            "unbounded month": lambda d: extract(d)["inputs"][1].update(pattern=".*"),
            "extra runner input": lambda d: extract(d)["inputs"].append({"id": "other", "type": "string", "required": False, "description": "Unsupported input"}),
            "array enum": lambda d: d["workflows"][2]["modes"][0]["inputs"][1].update(enum=["wrong constraint"]),
            "invalid regex": lambda d: d["workflows"][1]["modes"][0]["inputs"][1].update(pattern="["),
            "missing hosted startup": lambda d: extract(d)["hosted"].pop("instructions"),
            "missing all-tab lookup": lambda d: extract(d)["permissions"][2]["read"].pop(0),
            "prior-tab write scope": lambda d: extract(d)["permissions"][2]["write"][0].update(scope="authorised-workbook-all-tabs-read-only"),
        }
        for label, mutate in mutations.items():
            with self.subTest(label=label):
                doc = copy.deepcopy(self.manifest)
                mutate(doc)
                result = self.validate(doc)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_schema_rejects_unknown_fields_and_invalid_types(self):
        for mutate in (
            lambda d: d.update(model="small"),
            lambda d: d["workflows"][0]["modes"][0]["hosted"].update(enabled="false"),
            lambda d: d["workflows"][0]["modes"][0]["inputs"][0].update(type="untyped"),
            lambda d: d["workflows"][1]["modes"][0]["hosted"].pop("reason"),
            lambda d: d["workflows"][1]["modes"][2]["permissions"][0]["write"].append({"action": "upload", "scope": "folder"}),
            lambda d: d["workflows"][1]["modes"][2]["inputs"][0].update(required=False),
            lambda d: d["workflows"][1]["modes"][2]["inputs"][1].update(pattern=".*"),
            lambda d: d["workflows"][0]["modes"][0]["inputs"].append({"id": "settings", "type": "object", "required": False, "description": "Unsupported override"}),
            lambda d: d["workflows"][0]["modes"][0]["permissions"][0]["write"].append({"action": "update", "scope": "any"}),
            lambda d: d["workflows"][0]["modes"][0]["engine_capabilities"][0]["operations"].append("approve"),
        ):
            doc = copy.deepcopy(self.manifest)
            mutate(doc)
            with self.assertRaises(jsonschema.ValidationError):
                jsonschema.validate(doc, self.schema)

    def test_host_contract_is_informational_and_apps_are_derived(self):
        for workflow in self.manifest["workflows"]:
            for mode in workflow["modes"]:
                self.assertNotIn("apps", mode)
                for criterion in mode["acceptance"]:
                    self.assertEqual(set(criterion), {"id", "description"})
        doc = copy.deepcopy(self.manifest)
        extract = doc["workflows"][1]["modes"][2]
        for item in extract["inputs"]:
            item["description"] = "Reworded help text."
        for criterion in extract["acceptance"]:
            criterion["description"] = "Reworded explanation; host checks remain authoritative."
        jsonschema.validate(doc, self.schema)
        result = self.validate(doc)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_setup_rejects_widened_authority_and_missing_checks(self):
        def setup(doc):
            return doc["workflows"][0]["modes"][0]

        mutations = {
            "disabled setup": lambda m: m["hosted"].update(enabled=False),
            "no startup restriction": lambda m: m["hosted"].pop("instructions"),
            "remote write": lambda m: m["permissions"][0]["write"].append({"action": "update", "scope": "source"}),
            "broader read": lambda m: m["permissions"][1]["read"][0].update(scope="all-folders"),
            "manage connections": lambda m: m["permissions"][1]["read"].append({"action": "connections.manage", "scope": "account"}),
            "approval capability": lambda m: m["engine_capabilities"][0]["operations"].append("approve"),
            "entity discovery": lambda m: m["engine_capabilities"][0]["operations"].append("entity"),
            "binding write": lambda m: m["engine_capabilities"][0]["operations"].append("bindings.write"),
            "missing result reasons": lambda m: m["hosted"].pop("result_reasons"),
            "conflated result reasons": lambda m: m["hosted"]["result_reasons"].pop("waiting_for_user"),
            "prebuilt settings input": lambda m: m["inputs"].append({"id": "settings", "type": "object", "required": False, "description": "Unsupported override"}),
            "untyped input": lambda m: m["inputs"][0].update(type="object"),
            "missing question": lambda m: m["inputs"].pop(),
            "unknown check": lambda m: m["acceptance"][0].update(id="unknown-setup-check"),
            "missing check": lambda m: m["acceptance"].pop(),
            "extra input": lambda m: m["inputs"].append({"id": "host_binding", "type": "object", "required": False, "description": "Untrusted binding"}),
        }
        for label, mutate in mutations.items():
            with self.subTest(label=label):
                doc = copy.deepcopy(self.manifest)
                mutate(setup(doc))
                result = self.validate(doc)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_synthetic_setup_settings_reuse_and_missing_answers(self):
        fixture = json.loads((ROOT / "tests/fixtures/hosted-setup-contract.json").read_text())
        settings = fixture["settings"]
        jsonschema.validate(settings, json.loads((ROOT / "schemas/settings.schema.json").read_text()))
        mode = self.manifest["workflows"][0]["modes"][0]
        self.assertEqual([i["id"] for i in mode["inputs"]], ["entity"])
        self.assertEqual(mode["engine_capabilities"][0]["operations"], ["settings"])
        self.assertEqual([i["id"] for i in mode["inputs"] if i["required"]], ["entity"])
        self.assertTrue(all(not p["write"] for p in mode["permissions"]))
        expected = fixture["expected_outcomes"]
        self.assertEqual(expected["missing_answer"], {"status": "in_progress", "reason": "waiting_for_user"})
        self.assertEqual(expected["missing_connection"], {"status": "in_progress", "reason": "waiting_for_connection"})
        self.assertEqual(expected["unresolved_evidence"], {"status": "in_progress", "reason": "incomplete_evidence"})
        self.assertEqual(mode["hosted"]["result_reasons"], {v["reason"]: v["status"] for v in expected.values()})
        with tempfile.TemporaryDirectory() as tmp:
            entity = Path(tmp) / settings["entity"]["id"]
            entity.mkdir()
            path = entity / "settings.json"
            def check(value):
                path.write_text(json.dumps(value))
                result = subprocess.run([
                    "python3", str(ROOT / "engine/state/finance_state.py"),
                    "settings", "--root", tmp, "--id", entity.name,
                ], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)
            self.assertTrue(check(settings)["complete"])
            incomplete = copy.deepcopy(settings)
            del incomplete["company"]["gstin"]
            result = check(incomplete)
            self.assertFalse(result["complete"])
            self.assertEqual(result["missing"], ["company.gstin"])
            # The script accepts absent accounting; the host must require an explicit answer.
            no_accounting = copy.deepcopy(settings)
            del no_accounting["accounting"]
            result = check(no_accounting)
            self.assertTrue(result["complete"])
            self.assertFalse(result["can_post"])

    def test_synthetic_host_acceptance_fixture_shape(self):
        # This checks seed data and declaration agreement, not runtime preflight or dedup.
        fixture = json.loads((ROOT / "tests/fixtures/hosted-extract-contract.json").read_text())
        self.assertEqual(fixture["settings"]["review"]["format"], "app")
        settings_schema = json.loads((ROOT / "schemas/settings.schema.json").read_text())
        jsonschema.validate(fixture["settings"], settings_schema)
        self.assertTrue(fixture["session"]["verified_preconnected"])
        self.assertNotIn("COMPOSIO_MANAGE_CONNECTIONS", fixture["session"]["agent_tools"])
        self.assertEqual(fixture["local_records"], [])
        workbook = fixture["workbook"]
        self.assertEqual(workbook["write_tabs"], ["Nov '26", "Accounts"])
        self.assertEqual(workbook["read_tabs"], "all-tabs-in-authorised-workbook")
        self.assertEqual(fixture["settings"]["review"]["where"], workbook["id"])
        grant = fixture["resource_grants"]["review"]
        self.assertEqual(grant["workbook"], workbook["id"])
        self.assertEqual(grant["read_tabs"], workbook["read_tabs"])
        self.assertEqual(grant["write_tabs"], workbook["write_tabs"])
        self.assertIn(grant["account_id"], fixture["session"]["active_account_ids"])
        prior_row = workbook["tabs"]["Oct '26"][0]
        self.assertEqual(prior_row["File"], fixture["month_pdfs"][0]["name"])
        self.assertNotIn("Oct '26", workbook["write_tabs"])
        self.assertEqual(set(fixture["unsupported_review_formats"]), {"sheet", "file", "inline", "unknown", None})
        self.assertEqual(set(fixture["missing_access_cases"]), {"unverified-session", "expired-access", "missing-workbook", "missing-grant"})
        extract = self.manifest["workflows"][1]["modes"][2]
        review = next(p for p in extract["permissions"] if p["app"] == "review")
        self.assertEqual(review["read"], [
            {"action": "tabs.list", "scope": "authorised-workbook-all-tabs-read-only"},
            {"action": "read", "scope": "authorised-workbook-all-tabs-read-only"},
        ])
        self.assertEqual({op["scope"] for op in review["write"]}, {"authorised-workbook-month-tab-and-accounts-tab"})
        instructions = extract["hosted"]["instructions"]
        self.assertIn("review.format = app", instructions)
        self.assertIn("COMPOSIO_MANAGE_CONNECTIONS", instructions)
        self.assertIn("stop and report", instructions)

    def test_rejects_symlinked_references_and_modified_script_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("schemas", "skills", "engine"):
                shutil.copytree(ROOT / name, root / name)
            baseline = self.validate(self.manifest, root)
            self.assertEqual(baseline.returncode, 0, baseline.stdout + baseline.stderr)
            reference = root / "skills/ap-bills/references/extract.md"
            original = reference.read_text()
            reference.unlink()
            reference.symlink_to(ROOT / "skills/ap-bills/references/extract.md")
            result = self.validate(self.manifest, root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("symlinked", result.stdout)
            reference.unlink()
            reference.write_text(original)
            script = root / "skills/ap-bills/scripts/finance_state.py"
            script.write_text(script.read_text() + "\n# unexpected change\n")
            result = self.validate(self.manifest, root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("differs from engine source", result.stdout)
