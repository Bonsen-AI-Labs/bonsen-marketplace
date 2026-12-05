// The workflow profile: schema, validator CLI, and the rules that keep connected mode honest.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const root = join(fileURLToPath(import.meta.url), "../..");
const { validateProfile } = await import(join(root, "skills/invoice-sop/scripts/workflow-profile.mjs"));
const schema = JSON.parse(readFileSync(join(root, "skills/invoice-sop/references/workflow-profile.schema.json"), "utf8"));

const good = () => ({
  format: "bonsen.finance.profile/v1",
  updated: "2026-12-04",
  sources: [{ kind: "google_drive", location: "Invoices/2026" }],
  outputs: [{ kind: "csv_excel" }, { kind: "xero" }],
  workflow: { reviewer: "Asha", approver: "Ravi", frequency: "monthly", organisation: "month_folder" },
});

test("a complete profile is valid and uploads need no location", () => {
  assert.deepEqual(validateProfile(good()), []);
  const upload = good();
  upload.sources = [{ kind: "upload" }];
  assert.deepEqual(validateProfile(upload), []);
});

test("the schema file lists the same kinds the validator accepts", () => {
  assert.deepEqual(schema.$defs.source.properties.kind.enum, ["upload", "google_drive", "gmail", "outlook", "sharepoint_onedrive", "notion", "dropbox", "box", "other"]);
  assert.deepEqual(schema.$defs.output.properties.kind.enum, ["csv_excel", "zoho_books", "xero", "quickbooks", "other"]);
  assert.equal(schema.properties.format.const, "bonsen.finance.profile/v1");
});

test("the validator rejects bad profiles with a reason", () => {
  const bad = (mutate, pattern) => {
    const p = good();
    mutate(p);
    const errors = validateProfile(p);
    assert.ok(errors.some((e) => pattern.test(e)), `${pattern}: ${errors.join("; ")}`);
  };
  bad((p) => (p.format = "x"), /format/);
  bad((p) => (p.sources = []), /sources/);
  bad((p) => (p.sources = [{ kind: "dropbox_paper" }]), /kind/);
  bad((p) => (p.sources = [{ kind: "other" }]), /label/);
  bad((p) => (p.outputs = [{ kind: "zoho_push" }]), /kind/);
  bad((p) => (p.workflow.frequency = "hourly"), /frequency/);
  bad((p) => (p.workflow.organisation = "chaos"), /organisation/);
  bad((p) => (p.extra = 1), /extra/);
  bad((p) => (p.updated = "yesterday"), /updated/);
});

test("connected Bonsen mode is only valid with a SharePoint or OneDrive source", () => {
  const p = good();
  p.mode = "connected";
  assert.ok(validateProfile(p).some((e) => /SharePoint/.test(e)));
  p.sources = [{ kind: "sharepoint_onedrive", location: "Finance/Invoices" }];
  assert.deepEqual(validateProfile(p), []);
  p.mode = "connected-v2";
  assert.deepEqual(validateProfile(p), []);
  p.mode = "local";
  assert.deepEqual(validateProfile(good()), []);
});

test("the CLI validates a file and exits 1 with the reasons", () => {
  const dir = mkdtempSync(join(tmpdir(), "profile-"));
  const run = (obj) => {
    const f = join(dir, "p.json");
    writeFileSync(f, JSON.stringify(obj));
    return spawnSync(process.execPath, [join(root, "skills/invoice-sop/scripts/workflow-profile.mjs"), "validate", f], { encoding: "utf8" });
  };
  const ok = run(good());
  assert.equal(ok.status, 0, ok.stderr);
  assert.match(ok.stdout, /valid/i);
  const p = good();
  p.sources = [];
  const bad = run(p);
  assert.equal(bad.status, 1);
  assert.match(bad.stderr, /sources/);
});
