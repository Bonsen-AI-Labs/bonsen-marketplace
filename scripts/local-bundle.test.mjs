import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const cli = fileURLToPath(new URL("../plugins/bonsen-finance/skills/invoice-sop/scripts/local-bundle.mjs", import.meta.url));
const fixture = fileURLToPath(new URL("./fixtures/local-review.bundle.json", import.meta.url));
const run = (...args) => spawnSync(process.execPath, [cli, ...args], { encoding: "utf8" });

test("the validator accepts the platform browser fixture", () => {
  const result = run("validate", fixture);
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /1 invoice.*2026-11/);
});

test("the validator rejects evidence outside the declared PDF and duplicate invoice IDs", (t) => {
  const directory = mkdtempSync(join(tmpdir(), "bonsen-review-input-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const path = join(directory, "bundle.json");
  const data = JSON.parse(readFileSync(fixture, "utf8"));
  data.invoices[0].verification.total.evidence.page = 2;
  writeFileSync(path, JSON.stringify(data));
  const page = run("validate", path);
  assert.equal(page.status, 1);
  assert.match(page.stderr, /verification\.total\.evidence\.page/);

  data.invoices[0].verification.total.evidence.page = 1;
  data.invoices.push(data.invoices[0]);
  writeFileSync(path, JSON.stringify(data));
  const duplicate = run("validate", path);
  assert.equal(duplicate.status, 1);
  assert.match(duplicate.stderr, /duplicate invoice id/i);
});

test("PDF metadata uses the exact original basename, bytes and SHA-256", (t) => {
  const directory = mkdtempSync(join(tmpdir(), "bonsen-review-pdf-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const bytes = Buffer.from("%PDF-1.4\nExample synthetic bytes\n%%EOF\n");
  const path = join(directory, "Invoice 1.pdf");
  writeFileSync(path, bytes);
  const result = run("pdf-metadata", path);
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(JSON.parse(result.stdout), [{
    name: "Invoice 1.pdf",
    size: bytes.length,
    sha256: createHash("sha256").update(bytes).digest("hex"),
  }]);
});

test("the plugin defers marketplace authentication until use", () => {
  const marketplace = JSON.parse(readFileSync(new URL("../.agents/plugins/marketplace.json", import.meta.url), "utf8"));
  const plugin = marketplace.plugins.find(({ name }) => name === "bonsen-finance");
  assert.equal(plugin.policy.authentication, "ON_USE");
});
